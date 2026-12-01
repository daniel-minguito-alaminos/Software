"""Look up a company by Firmenbuch number using the JustizOnline HVD extract service."""

import os
import re
from collections.abc import Iterable
from datetime import datetime, timezone
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel

from partner_check_contract import (
    PartnerCheckInput,
    PartnerIdentifiers,
    PartnerSourceError,
    PartnerSourceResult,
)
from partner_check_identifiers import missing_source_inputs, resolve_source_identity

SOURCE_URL = "https://justizonline.gv.at/jop/api/at.gv.justiz.fbw/ws/auszug_v2"
SOAP_NS = "http://www.w3.org/2003/05/soap-envelope"
REQUEST_NS = "ns://firmenbuch.justiz.gv.at/Abfrage/v2/AuszugRequest"
RESPONSE_NS = "ns://firmenbuch.justiz.gv.at/Abfrage/v2/AuszugResponse"
NS = {"soap": SOAP_NS, "fb": RESPONSE_NS}
ABSENT_RECORD_REASON = re.compile(
    r"(?:(?:firma|rechtsträger|firmenbuchnummer)(?:\s+(?:fn\s*)?(?P<number>[0-9]{1,6}\s*[a-z]))?"
    r"\s+(?:wurde\s+|ist\s+)?(?:nicht gefunden|nicht vorhanden|nicht im firmenbuch eingetragen|existiert nicht)"
    r"|kein(?:e|en)?\s+(?:firma|rechtsträger|eintrag)\s+(?:gefunden|vorhanden))\.?$",
    re.IGNORECASE,
)
REPRESENTATIVE_ROLES = re.compile(r"geschäftsführ|vorstandsmitglied|^vorstand|^prokur|liquidator", re.I)


class FirmenbuchRepresentative(BaseModel):
    person_id: str
    name: str
    role_code: str | None = None
    role: str | None = None
    representation: str | None = None


class FirmenbuchCompany(BaseModel):
    firmenbuch_number: str
    company_name: str
    legal_form: str | None = None
    registered_office: str | None = None
    address: str | None = None
    business_activity: str | None = None
    representatives: list[FirmenbuchRepresentative]


class FirmenbuchDetails(BaseModel):
    source_url: str | None = None
    lookup_identifier: str
    company: FirmenbuchCompany | None = None
    matched_identifiers: dict[str, str] | None = None
    reference_date: str | None = None
    provider_checked_at: str | None = None
    checksum: str | None = None
    scope: str | None = None


def _attribute(element: ET.Element, name: str) -> str | None:
    return element.get(f"{{{RESPONSE_NS}}}{name}", "").strip() or None


def _field(element: ET.Element, path: str) -> str | None:
    value = element.findtext(path, namespaces=NS)
    return (value or "").strip() or None


def _join(values: Iterable[str | None], separator: str = " ") -> str | None:
    return separator.join(value for value in values if value) or None


def _lines(element: ET.Element, tag: str) -> str | None:
    return _join((item.text or "").strip() for item in element.findall(f"fb:{tag}", NS))


def _current_blocks(element: ET.Element, tag: str) -> list[ET.Element]:
    candidates = [
        item for item in element.findall(f"fb:{tag}", NS)
        if _attribute(item, "AUFRECHT") not in {"false", "0"}
        and _attribute(item, "MIT_FIRMA_GELOESCHT_DURCH_VNR") is None
    ]
    current = [item for item in candidates if _attribute(item, "AUFRECHT") in {"true", "1"}]
    return current or candidates


def _company_address(element: ET.Element) -> str | None:
    street = _lines(element, "STELLE") or _join(
        _field(element, f"fb:{tag}") for tag in ("STRASSE", "HAUSNUMMER", "STIEGE", "TUERNUMMER")
    )
    locality = _join((_field(element, "fb:PLZ"), _field(element, "fb:ORT")))
    return _join((street, locality, _field(element, "fb:STAAT")), ", ")


def _person_name(element: ET.Element) -> str | None:
    formatted = _lines(element, "NAME_FORMATIERT") or _lines(element, "BEZEICHNUNG")
    if formatted:
        return formatted
    first_name = _field(element, "fb:VORNAME")
    surname = _field(element, "fb:NACHNAME")
    if first_name and surname and surname.casefold().startswith(first_name.casefold() + " "):
        return surname
    return _join((first_name, surname))


def _representatives(extract: ET.Element) -> list[FirmenbuchRepresentative]:
    names: dict[str, set[str]] = {}
    for person in extract.findall("fb:PER", NS):
        person_id = _attribute(person, "PNR")
        if person_id:
            names.setdefault(person_id, set()).update(
                name for item in _current_blocks(person, "PE_DKZ02")
                if (name := _person_name(item))
            )

    people = []
    for function in extract.findall("fb:FUN", NS):
        person_id = _attribute(function, "PNR")
        person_names = names.get(person_id or "", set())
        if person_id is None or len(person_names) != 1:
            continue
        role = _attribute(function, "FKENTEXT")
        role_code = _attribute(function, "FKEN")
        blocks = _current_blocks(function, "FU_DKZ10")
        if not blocks and function.find("fb:FU_DKZ10", NS) is not None:
            continue
        representation = _join(dict.fromkeys(
            evidence for block in blocks for evidence in (
                _field(block, "fb:VART/fb:TEXT"),
                _field(block, "fb:VSBEIDE/fb:TEXT"),
                _lines(block, "TXTVERTR"),
                _lines(block, "VERTRETUNGSBEFUGTNURFUER"),
            ) if evidence
        ), " · ")
        if not representation and role_code != "GF" and not REPRESENTATIVE_ROLES.search(role or ""):
            continue
        representative = FirmenbuchRepresentative(
            person_id=person_id, name=next(iter(person_names)), role_code=role_code,
            role=role, representation=representation,
        )
        if representative not in people:
            people.append(representative)
    return people


def _one_value(values: Iterable[str | None]) -> str | None:
    present = {value for value in values if value}
    return next(iter(present)) if len(present) == 1 else None


def _is_no_record(reason: str, lookup_number: str) -> bool:
    match = ABSENT_RECORD_REASON.fullmatch(" ".join(reason.split()))
    if match is None:
        return False
    number = match.group("number")
    return number is None or number.replace(" ", "").lower().zfill(7) == lookup_number.zfill(7)


def _request_body(number: str, reference_date: str) -> bytes:
    envelope = ET.Element(f"{{{SOAP_NS}}}Envelope")
    body = ET.SubElement(envelope, f"{{{SOAP_NS}}}Body")
    request = ET.SubElement(body, f"{{{REQUEST_NS}}}AUSZUG_V2_REQUEST")
    for tag, value in (("FNR", number), ("STICHTAG", reference_date), ("UMFANG", "Kurzinformation")):
        ET.SubElement(request, f"{{{REQUEST_NS}}}{tag}").text = value
    return ET.tostring(envelope, encoding="utf-8", xml_declaration=True)


async def _fetch_extract(number: str, reference_date: str, api_key: str) -> httpx.Response:
    # The partner check service enforces CHECK_FIRMENBUCH_TIMEOUT_SECONDS.
    async with httpx.AsyncClient(timeout=None) as client:
        return await client.post(
            SOURCE_URL,
            content=_request_body(number, reference_date),
            headers={"X-API-KEY": api_key, "Content-Type": "application/soap+xml;charset=UTF-8"},
        )


async def check_firmenbuch(request: PartnerCheckInput) -> PartnerSourceResult:
    number = request.firmenbuch_number
    if number is None:
        return missing_source_inputs(request)["Firmenbuch"]

    details = FirmenbuchDetails(source_url=SOURCE_URL, lookup_identifier=number)
    checked_at = datetime.now(timezone.utc)

    def unavailable(code: str, message: str, *, attempted: bool = True) -> PartnerSourceResult:
        return PartnerSourceResult(
            source="Firmenbuch", status="unavailable", finding=None,
            checked_at=checked_at if attempted else None,
            error=PartnerSourceError(code=code, message=message),
            details=details.model_dump(exclude_none=True),
        )

    def checked(finding: str) -> PartnerSourceResult:
        return PartnerSourceResult(
            source="Firmenbuch", status="checked", finding=finding,
            checked_at=checked_at, details=details.model_dump(exclude_none=True),
        )

    api_key = os.getenv("FIRMENBUCH_API_KEY", "").strip()
    if not api_key:
        demo_enabled = os.getenv("FIRMENBUCH_DEMO_MODE", "").strip().lower() == "true"
        if demo_enabled and number == "000000a":
            details.source_url = None
            details.company = FirmenbuchCompany(
                firmenbuch_number=number,
                company_name="Demo Bau GmbH",
                legal_form="GmbH",
                registered_office="Wien",
                representatives=[],
            )
            return unavailable(
                "firmenbuch_demo", "Demo result - simulated Firmenbuch data.", attempted=False
            )
        return unavailable("api_key_not_configured", "The Firmenbuch API key is not configured.", attempted=False)

    reference_date = checked_at.astimezone(ZoneInfo("Europe/Vienna")).date().isoformat()
    details.reference_date = reference_date
    try:
        response = await _fetch_extract(number, reference_date, api_key)
    except httpx.TimeoutException:
        return unavailable("timeout", "Firmenbuch did not respond in time.")
    except httpx.RequestError:
        return unavailable("provider_error", "Firmenbuch could not be reached.")

    if response.status_code in {401, 403}:
        return unavailable("invalid_api_key", "Firmenbuch rejected the configured API key.")
    if response.status_code == 429:
        return unavailable("rate_limited", "Firmenbuch is limiting requests. Try again later.")

    try:
        xml = response.content.decode("utf-8-sig")
        if "<!DOCTYPE" in xml:
            raise ValueError("DOCTYPE is unsupported")
        envelope = ET.fromstring(xml)
    except (UnicodeError, ValueError, ET.ParseError):
        return unavailable("invalid_response", "Firmenbuch did not return a readable extract.")

    body = envelope.find("soap:Body", NS) if envelope.tag == f"{{{SOAP_NS}}}Envelope" else None
    if body is None or len(body) != 1:
        return unavailable("invalid_response", "Firmenbuch returned an unexpected response.")

    payload = body[0]
    if payload.tag == f"{{{SOAP_NS}}}Fault":
        reasons = payload.findall("soap:Reason/soap:Text", NS)
        if (response.is_success or response.status_code in {400, 404, 500}) and any(
            _is_no_record(reason.text or "", number) for reason in reasons
        ):
            return checked("no_record")
        return unavailable("provider_error", "Firmenbuch could not complete the lookup.")

    if not response.is_success:
        return unavailable("provider_error", "Firmenbuch could not complete the lookup.")
    if payload.tag != f"{{{RESPONSE_NS}}}AUSZUG_V2_RESPONSE":
        return unavailable("invalid_response", "Firmenbuch returned an unexpected extract.")

    returned_number = re.sub(r"\s+", "", _attribute(payload, "FNR") or "")
    if not re.fullmatch(r"[0-9]{1,6}[A-Za-z]", returned_number):
        return checked("ambiguous_match")
    returned = PartnerIdentifiers(firmenbuch_number=returned_number)
    companies = payload.findall("fb:FIRMA", NS)
    if len(companies) > 1 or resolve_source_identity(request, returned).status != "verified":
        return checked("ambiguous_match")
    if not companies:
        return unavailable("invalid_response", "The extract did not include a company record.")

    company = companies[0]
    names = {
        value for item in _current_blocks(company, "FI_DKZ02")
        if (value := _lines(item, "BEZEICHNUNG"))
    }
    if len(names) > 1:
        return checked("ambiguous_match")
    if not names:
        return unavailable("invalid_response", "The extract did not include a company name.")

    details.company = FirmenbuchCompany(
        firmenbuch_number=returned.firmenbuch_number,
        company_name=next(iter(names)),
        address=_one_value(_company_address(item) for item in _current_blocks(company, "FI_DKZ03")),
        legal_form=_one_value(
            _field(item, "fb:RECHTSFORM/fb:TEXT") or _field(item, "fb:RECHTSFORM/fb:CODE")
            for item in _current_blocks(company, "FI_DKZ07")
        ),
        registered_office=_one_value(
            _field(item, "fb:SITZ") or _field(item, "fb:ORTNR/fb:TEXT")
            for item in _current_blocks(company, "FI_DKZ06")
        ),
        business_activity=_one_value(_lines(item, "TEXT") for item in _current_blocks(company, "FI_DKZ05")),
        representatives=_representatives(payload),
    )
    details.matched_identifiers = returned.model_dump(exclude_none=True)
    details.provider_checked_at = _attribute(payload, "ABFRAGEZEITPUNKT")
    details.reference_date = _attribute(payload, "STICHTAG") or reference_date
    details.checksum = _attribute(payload, "PRUEFSUMME")
    details.scope = _attribute(payload, "UMFANG")
    return checked("found")
