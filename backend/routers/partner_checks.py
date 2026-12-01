import asyncio
import re
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlmodel import Session, select

from auth_session import CurrentUser
from bmf import check_bmf
from database import get_session
from firmenbuch import FirmenbuchDetails, check_firmenbuch
from gisa import GisaLicence, check_gisa
from hfu import HfuCheckDetails, check_hfu
from models import PartnerCheck, User
from partner_check_contract import (
    AUSTRIAN_VAT_NUMBER_PATTERN,
    PartnerCheckInput,
    PartnerSourceError,
    PartnerSourceResult,
    normalize_vat_number,
)
from partner_check_service import get_source_timeouts, run_source
from vies import check_vat_number

router = APIRouter(tags=["partner-checks"])
SessionDep = Annotated[Session, Depends(get_session)]


class PartnerCheckRequest(BaseModel):
    identifier: str | None = None
    firmenbuch_number: str | None = None


class SourceResult(BaseModel):
    name: str
    status: Literal["checked", "missing_input", "unavailable", "not_implemented"]
    valid: bool | None = None
    finding: Literal[
        "confirmed_match", "possible_match", "no_match", "listed", "not_listed",
        "active", "inactive", "no_record", "ambiguous_match", "unknown", "found",
    ] | None = None
    checked_at: datetime | None = None
    hfu_details: HfuCheckDetails | None = None
    firmenbuch_details: FirmenbuchDetails | None = None
    gisa_licences: list[GisaLicence] | None = None
    error: PartnerSourceError | None = None


class PartnerCheckResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    identifier: str
    organization_id: int
    checked_at: datetime
    sources: list[SourceResult]


def require_organization(user: User) -> int:
    if user.organization_id is None:
        raise HTTPException(
            status_code=403,
            detail="Your account must be linked to an organization.",
        )
    return user.organization_id


async def check_manual_vies(identifier: str | None) -> SourceResult:
    if identifier is None:
        return SourceResult(name="VIES", status="missing_input")
    try:
        valid = await check_vat_number(identifier)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        return SourceResult(name="VIES", status="unavailable")
    return SourceResult(name="VIES", status="checked", valid=valid)


def manual_source_result(name: str, result: PartnerSourceResult) -> SourceResult:
    hfu_details = None
    if result.source == "HFU" and result.status == "checked":
        hfu_details = HfuCheckDetails.model_validate(result.details)
    details = result.details or {}
    return SourceResult(
        name=name,
        status=result.status,
        finding=result.finding,
        checked_at=result.checked_at,
        hfu_details=hfu_details,
        firmenbuch_details=(
            details if result.source == "Firmenbuch" and "lookup_identifier" in details else None
        ),
        gisa_licences=details.get("licences") if result.source == "GISA" else None,
        error=result.error if result.source in {"Firmenbuch", "GISA"} else None,
    )


@router.post(
    "/partner-check",
    response_model=PartnerCheckResult,
    response_model_exclude_none=True,
)
async def check_partner(
    body: PartnerCheckRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    organization_id = require_organization(current_user)
    identifier = normalize_vat_number(body.identifier) if body.identifier is not None else None

    if identifier is not None and not re.fullmatch(AUSTRIAN_VAT_NUMBER_PATTERN, identifier):
        raise HTTPException(
            status_code=422,
            detail="Enter an Austrian VAT / UID number: ATU followed by eight digits.",
        )

    if identifier is None and body.firmenbuch_number is None:
        raise HTTPException(status_code=422, detail="Enter an Austrian VAT / UID or Firmenbuch number.")

    try:
        request = PartnerCheckInput(vat_number=identifier, firmenbuch_number=body.firmenbuch_number)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail="Enter a valid Firmenbuch number, for example 34160k.",
        ) from exc
    timeouts = get_source_timeouts()
    vies_result, bmf_result, hfu_result, firmenbuch_result, gisa_result = await asyncio.gather(
        check_manual_vies(identifier),
        run_source("BMF", request, check_bmf, timeouts["BMF"]),
        run_source("HFU", request, check_hfu, timeouts["HFU"]),
        run_source("Firmenbuch", request, check_firmenbuch, timeouts["Firmenbuch"]),
        run_source("GISA", request, check_gisa, timeouts["GISA"]),
    )

    sources = [
        vies_result,
        manual_source_result("BMF Fake Company List", bmf_result),
        manual_source_result("HFU List", hfu_result),
        manual_source_result("Firmenbuch", firmenbuch_result),
        manual_source_result("GISA", gisa_result),
    ]

    check = PartnerCheck(
        identifier=identifier or request.firmenbuch_number,
        organization_id=organization_id,
        initiated_by_user_id=current_user.id,
        sources=[source.model_dump(mode="json", exclude_none=True) for source in sources],
    )
    session.add(check)
    session.commit()
    session.refresh(check)
    return check


@router.get(
    "/partner-checks",
    response_model=list[PartnerCheckResult],
    response_model_exclude_none=True,
)
def list_partner_checks(current_user: CurrentUser, session: SessionDep):
    organization_id = require_organization(current_user)
    statement = (
        select(PartnerCheck)
        .where(PartnerCheck.organization_id == organization_id)
        .order_by(PartnerCheck.checked_at.desc(), PartnerCheck.id.desc())
    )
    return session.exec(statement).all()


@router.get(
    "/partner-checks/{check_id}",
    response_model=PartnerCheckResult,
    response_model_exclude_none=True,
)
def get_partner_check(
    check_id: int,
    current_user: CurrentUser,
    session: SessionDep,
):
    organization_id = require_organization(current_user)
    statement = select(PartnerCheck).where(
        PartnerCheck.id == check_id,
        PartnerCheck.organization_id == organization_id,
    )
    check = session.exec(statement).first()
    if check is None:
        raise HTTPException(status_code=404, detail="Partner check not found.")
    return check
