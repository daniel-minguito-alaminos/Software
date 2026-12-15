import asyncio
import logging
import math
import os
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from pydantic import JsonValue
from sqlmodel import Session

from bmf import BMF_DATASET_ID, check_bmf
from firmenbuch import check_firmenbuch
from gisa import check_gisa
from hfu import check_hfu
from models import BmfDataset
from partner_check_contract import (
    MultiSourceCheckResult,
    PartnerCheckInput,
    PartnerIdentifiers,
    PartnerSourceError,
    PartnerSourceResult,
    SourceName,
    summarize_source_results,
)
from partner_check_identifiers import SOURCE_FIELDS, missing_source_inputs, resolve_source_identity
from vies import check_vat_number


SourceAdapter = Callable[[PartnerCheckInput], Awaitable[PartnerSourceResult]]
DEFAULT_TIMEOUT_SECONDS = 10.0
logger = logging.getLogger(__name__)


def get_source_timeouts() -> dict[SourceName, float]:
    timeouts: dict[SourceName, float] = {}
    for source in SOURCE_FIELDS:
        setting = f"CHECK_{source.upper()}_TIMEOUT_SECONDS"
        try:
            seconds = float(os.getenv(setting, str(DEFAULT_TIMEOUT_SECONDS)))
        except ValueError as exc:
            raise ValueError(f"{setting} must be a positive number of seconds.") from exc
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError(f"{setting} must be a positive number of seconds.")
        timeouts[source] = seconds
    return timeouts


async def check_vies(request: PartnerCheckInput) -> PartnerSourceResult:
    vat_number = request.vat_number
    if vat_number is None:
        raise ValueError("A VIES lookup requires a VAT number.")
    valid = await check_vat_number(vat_number)
    return PartnerSourceResult(
        source="VIES",
        status="checked",
        finding="valid" if valid else "invalid",
        checked_at=datetime.now(timezone.utc),
    )


SOURCE_ADAPTERS: dict[SourceName, SourceAdapter] = {
    "VIES": check_vies,
    "BMF": check_bmf,
    "HFU": check_hfu,
    "Firmenbuch": check_firmenbuch,
    "GISA": check_gisa,
}



def bind_bmf_dataset(
    session: Session, adapters: Mapping[SourceName, SourceAdapter],
) -> Mapping[SourceName, SourceAdapter]:
    if adapters.get("BMF") is not check_bmf:
        return adapters

    async def check_with_snapshot(request: PartnerCheckInput) -> PartnerSourceResult:
        return await check_bmf(request, session.get(BmfDataset, BMF_DATASET_ID))

    return {**adapters, "BMF": check_with_snapshot}


def unavailable_source(
    source: SourceName,
    code: str,
    message: str,
    checked_at: datetime | None,
    details: dict[str, JsonValue] | None = None,
) -> PartnerSourceResult:
    return PartnerSourceResult(
        source=source,
        status="unavailable",
        finding=None,
        checked_at=checked_at,
        error=PartnerSourceError(code=code, message=message),
        details=details,
    )


async def run_source(
    source: SourceName,
    request: PartnerCheckInput,
    adapter: SourceAdapter | None,
    timeout: float,
) -> PartnerSourceResult:
    if adapter is None:
        return unavailable_source(source, "adapter_not_configured", "This source is not connected yet.", None)

    attempted_at = datetime.now(timezone.utc)
    try:
        if adapter is check_gisa:
            # GISA manages its deadline so it can return licences found before detail requests time out.
            result = await check_gisa(request, timeout=timeout)
        else:
            result = await asyncio.wait_for(adapter(request), timeout=timeout)
        if not isinstance(result, PartnerSourceResult) or result.source != source:
            raise ValueError("The adapter returned a result for the wrong source or of the wrong type.")
        if result.status == "checked" and result.details and "matched_identifiers" in result.details:
            returned = PartnerIdentifiers.model_validate(result.details["matched_identifiers"])
            identity = resolve_source_identity(request, returned)
            if identity.status != "verified":
                return unavailable_source(
                    source,
                    identity.status,
                    "The source record could not be linked to the requested company.",
                    result.checked_at,
                    {"conflicting_fields": identity.conflicting_fields},
                )
        return result
    except TimeoutError:
        identifiers = {
            "HFU": request.vat_number,
            "Firmenbuch": request.firmenbuch_number,
            "GISA": request.gisa_number or request.firmenbuch_number,
        }
        details = {"lookup_identifier": identifiers[source]} if source in identifiers else None
        return unavailable_source(source, "timeout", "The source did not respond in time.", attempted_at, details)
    except HTTPException:
        return unavailable_source(source, "provider_error", "The source could not complete the lookup.", attempted_at)
    except Exception as exc:
        logger.warning("Partner check adapter %s failed: %s", source, type(exc).__name__)
        return unavailable_source(source, "adapter_error", "The source lookup failed.", attempted_at)


async def collect_source_results(
    request: PartnerCheckInput,
    adapters: Mapping[SourceName, SourceAdapter],
    timeouts: Mapping[SourceName, float],
) -> list[PartnerSourceResult]:
    missing = missing_source_inputs(request)
    eligible = [source for source in SOURCE_FIELDS if source not in missing]
    checked = await asyncio.gather(*(
        run_source(source, request, adapters.get(source), timeouts[source]) for source in eligible
    ))
    results = {**missing, **{result.source: result for result in checked}}
    return [results[source] for source in SOURCE_FIELDS]


async def run_combined_check(
    request: PartnerCheckInput,
    adapters: Mapping[SourceName, SourceAdapter],
    timeouts: Mapping[SourceName, float],
) -> MultiSourceCheckResult:
    sources = await collect_source_results(request, adapters, timeouts)
    completion, outcome = summarize_source_results(sources)
    return MultiSourceCheckResult(id=uuid4(), completion=completion, overall_result=outcome, sources=sources)
