import os
import re
from datetime import date, datetime, timezone
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel, JsonValue

from partner_check_contract import (
    AUSTRIAN_VAT_NUMBER_PATTERN,
    PartnerCheckInput,
    PartnerSourceError,
    PartnerSourceResult,
    normalize_vat_number,
)
from partner_check_identifiers import missing_source_inputs


DEFAULT_HFU_URL = "https://www.sozialversicherung.at/agh-ws-prod/DienstgeberAbfrageWS_3_0"
SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
OPERATION_NS = "http://AGHExternWS_3_0.extern_3_0.ws.agh.noegkk.sozvers.at/"


class HfuSoapFault(Exception):
    pass


class HfuMembership(BaseModel):
    employer_listed: bool
    sole_proprietor_listed: bool
    company_name: str | None = None
    company_address: str | None = None


class HfuCheckDetails(HfuMembership):
    reference_date: date


def build_hfu_request(caller_uid: str, contractor_uid: str, reference_date: date) -> bytes:
    envelope = ET.Element(f"{{{SOAP_NS}}}Envelope")
    body = ET.SubElement(envelope, f"{{{SOAP_NS}}}Body")
    request = ET.SubElement(body, f"{{{OPERATION_NS}}}dienstgeberAbfragen")
    ET.SubElement(request, "uidAuftraggeber").text = caller_uid
    ET.SubElement(request, "stichtag").text = reference_date.isoformat()
    contractor = ET.SubElement(request, "auftragnehmerRQ")
    ET.SubElement(contractor, "uidAuftragnehmer").text = contractor_uid
    return ET.tostring(envelope, encoding="utf-8", xml_declaration=True)


def parse_hfu_response(content: bytes, contractor_uid: str) -> HfuMembership:
    text = content.decode("utf-8-sig")
    if "<!DOCTYPE" in text.upper():
        raise ValueError("HFU responses must not contain a document type declaration.")
    envelope = ET.fromstring(text)
    body = envelope.find(f"{{{SOAP_NS}}}Body")
    if envelope.tag != f"{{{SOAP_NS}}}Envelope" or body is None:
        raise ValueError("The provider response is not a SOAP envelope.")
    if body.find(f"{{{SOAP_NS}}}Fault") is not None:
        raise HfuSoapFault("The HFU provider returned a SOAP fault.")

    response = body.find(f"{{{OPERATION_NS}}}dienstgeberAbfragenResponse")
    records = response.findall("{*}auftragnehmerRS") if response is not None else []
    if len(records) != 1:
        raise ValueError("The HFU response does not resolve the single requested contractor.")

    record = records[0]
    returned_uid = normalize_vat_number(record.findtext("{*}uid", default=""))
    if returned_uid and returned_uid != contractor_uid:
        raise ValueError("The HFU response contains a different contractor UID.")

    employer = record.findtext("{*}hfuListeDgJN", default="").strip()
    sole_proprietor = record.findtext("{*}hfuListeEpuJN", default="").strip()
    if employer not in {"J", "N"} or sole_proprietor not in {"J", "N"}:
        raise ValueError("The HFU response is missing explicit membership flags.")
    return HfuMembership(
        employer_listed=employer == "J",
        sole_proprietor_listed=sole_proprietor == "J",
        company_name=record.findtext("{*}auftragnehmerName", default="").strip() or None,
        company_address=record.findtext("{*}auftragnehmerHauptanschrift", default="").strip() or None,
    )


async def fetch_hfu_response(payload: bytes, *, url: str = DEFAULT_HFU_URL) -> bytes:
    async with httpx.AsyncClient(timeout=None) as client:
        response = await client.post(url, content=payload, headers={"Content-Type": "text/xml; charset=utf-8"})
        response.raise_for_status()
        return response.content


def unavailable(
    code: str, message: str, details: dict[str, JsonValue], checked_at: datetime | None,
) -> PartnerSourceResult:
    return PartnerSourceResult(
        source="HFU",
        status="unavailable",
        finding=None,
        checked_at=checked_at,
        error=PartnerSourceError(code=code, message=message),
        details=details,
    )


async def check_hfu(request: PartnerCheckInput) -> PartnerSourceResult:
    contractor_uid = request.vat_number
    if not contractor_uid or not contractor_uid.startswith("ATU"):
        return missing_source_inputs(request)["HFU"]

    url = os.getenv("HFU_URL", "").strip() or DEFAULT_HFU_URL
    details: dict[str, JsonValue] = {"source_url": url, "lookup_identifier": contractor_uid}
    caller_uid = normalize_vat_number(os.getenv("HFU_CALLER_UID", ""))
    if not re.fullmatch(AUSTRIAN_VAT_NUMBER_PATTERN, caller_uid):
        return unavailable("caller_not_configured", "An authorised HFU caller UID must be configured.", details, None)

    reference_date = datetime.now(ZoneInfo("Europe/Vienna")).date()
    details["reference_date"] = reference_date.isoformat()
    try:
        content = await fetch_hfu_response(
            build_hfu_request(caller_uid, contractor_uid, reference_date), url=url,
        )
        membership = parse_hfu_response(content, contractor_uid)
    except (httpx.HTTPError, HfuSoapFault):
        return unavailable("provider_error", "The HFU provider could not complete the lookup.", details, datetime.now(timezone.utc))
    except (ET.ParseError, ValueError):
        return unavailable("invalid_response", "The HFU response could not be verified.", details, datetime.now(timezone.utc))

    details.update(membership.model_dump(exclude_none=True))
    return PartnerSourceResult(
        source="HFU",
        status="checked",
        finding="listed" if membership.employer_listed or membership.sole_proprietor_listed else "not_listed",
        checked_at=datetime.now(timezone.utc),
        details=details,
    )
