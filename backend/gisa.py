import asyncio
import os
import re
from datetime import date, datetime, timezone
from typing import Literal
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel

from partner_check_contract import PartnerCheckInput, PartnerIdentifiers, PartnerSourceError, PartnerSourceResult
from partner_check_identifiers import missing_source_inputs, resolve_source_identity


GISA_V2_URL = "https://www.gisa.gv.at/gisa-svc-public/GisaPublicV2.svc/soap"
SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
GISA_NS = "http://gisa.wien.gv.at/public_svc/V2"
Operation = Literal["SearchPersonJur", "GetGewerbeV2"]


class GisaError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class ResponsiblePerson(BaseModel):
    first_name: str | None
    last_name: str | None


class GisaLicence(BaseModel):
    gisa_number: str
    company_name: str | None
    firmenbuch_number: str | None
    description: str | None
    status: Literal["active", "inactive", "unknown"] = "unknown"
    responsible_person: ResponsiblePerson | None = None
    detail_error: str | None = None


def _text(element: ET.Element, path: str) -> str | None:
    return element.findtext(path, default="").strip() or None


async def _call_gisa(
    client: httpx.AsyncClient, api_key: str, operation: Operation, fields: dict[str, str],
) -> ET.Element | None:
    envelope = ET.Element(f"{{{SOAP_NS}}}Envelope")
    body = ET.SubElement(envelope, f"{{{SOAP_NS}}}Body")
    method = ET.SubElement(body, f"{{{GISA_NS}}}{operation}")
    inputs = ET.SubElement(method, f"{{{GISA_NS}}}input")
    ET.SubElement(inputs, "Apikey").text = api_key
    for name, value in fields.items():
        ET.SubElement(inputs, name).text = value

    try:
        response = await client.post(
            GISA_V2_URL,
            content=ET.tostring(envelope, encoding="utf-8"),
            headers={
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction": f'"{GISA_NS}/IGisaPublic/{operation}"',
            },
        )
        response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise GisaError("timeout", "GISA did not respond in time.") from exc
    except httpx.HTTPError as exc:
        raise GisaError("provider_error", "GISA could not complete the lookup.") from exc

    try:
        xml = response.content.decode("utf-8-sig")
        if "<!DOCTYPE" in xml.upper():
            raise ValueError("Unexpected document type.")
        root = ET.fromstring(xml)
        result = root.find(
            f"{{{SOAP_NS}}}Body/{{{GISA_NS}}}{operation}Response/{{{GISA_NS}}}{operation}Result",
        )
        if root.tag != f"{{{SOAP_NS}}}Envelope" or result is None:
            raise ValueError("Unexpected SOAP response.")
    except (ValueError, ET.ParseError) as exc:
        raise GisaError("invalid_response", "The GISA SOAP response could not be verified.") from exc

    codes = {(entry.text or "").strip() for entry in result.findall("MeldungListe/Meldung/Code")}
    if "300" in codes:
        raise GisaError("invalid_api_key", "The configured GISA API key is invalid or expired.")
    return_code = _text(result, "Returncode")
    if return_code not in {None, "OK"}:
        if return_code == "ERROR" and operation == "GetGewerbeV2" and codes == {"1000"}:
            return None
        raise GisaError("provider_error", "GISA rejected the lookup.")
    return result


def _licence_status(licence: ET.Element, reference_date: date) -> Literal["active", "inactive", "unknown"]:
    start = _text(licence, "BerechtigungDaten/Berechtigung/RechtswirksamAb")
    end = _text(licence, "BerechtigungDaten/Berechtigung/EndigungDatum")
    suspended = _text(licence, "BerechtigungDaten/Berechtigung/Ruhend/IstRuhend")
    try:
        if suspended in {"true", "1"} or (end and datetime.fromisoformat(end).date() <= reference_date):
            return "inactive"
        if start and datetime.fromisoformat(start).date() > reference_date:
            return "inactive"
        if start and suspended in {"false", "0"}:
            return "active"
    except ValueError:
        pass
    return "unknown"


def _parse_licence(element: ET.Element, reference_date: date) -> GisaLicence:
    gisa_number = _text(element, "GISAZahl")
    if not gisa_number or not re.fullmatch(r"[0-9]{1,10}", gisa_number):
        raise GisaError("invalid_response", "GISA returned a record without a valid licence number.")

    holder = "InhaberDaten/Inhaber/JurPerson"
    firmenbuch = _text(element, f"{holder}/FBNummer")
    if firmenbuch and not re.fullmatch(r"[0-9]{1,6}[a-z]", firmenbuch.lower()):
        raise GisaError("invalid_response", "GISA returned an invalid Firmenbuch number.")

    manager = "GeschaeftsfuehrerDaten/Geschaeftsfuehrer/NatPerson"
    first = _text(element, f"{manager}/Vorname")
    last = _text(element, f"{manager}/Familienname")
    return GisaLicence(
        gisa_number=gisa_number,
        company_name=_text(element, f"{holder}/Firmenname"),
        firmenbuch_number=firmenbuch.lower() if firmenbuch else None,
        description=_text(element, "BerechtigungDaten/Berechtigung/Wortlaut"),
        status=_licence_status(element, reference_date),
        responsible_person=ResponsiblePerson(first_name=first, last_name=last) if first or last else None,
    )


async def _get_licence(
    client: httpx.AsyncClient, api_key: str, number: str, reference_date: date,
) -> GisaLicence | None:
    result = await _call_gisa(client, api_key, "GetGewerbeV2", {"GISAZahl": number})
    if result is None:
        return None
    entry = result.find("Gewerbe")
    if entry is None:
        raise GisaError("invalid_response", "GISA did not return the requested licence.")
    licence = _parse_licence(entry, reference_date)
    if int(licence.gisa_number) != int(number):
        raise GisaError("invalid_response", "GISA returned a different licence number.")
    return licence


async def _find_licences(
    client: httpx.AsyncClient, api_key: str, firmenbuch_number: str, reference_date: date, deadline: float,
) -> tuple[list[GisaLicence], bool]:
    requested = PartnerIdentifiers(firmenbuch_number=firmenbuch_number)
    async with asyncio.timeout_at(deadline):
        result = await _call_gisa(client, api_key, "SearchPersonJur", {
            "Firmenbuchnummer": firmenbuch_number.zfill(7),
            "SearchAuslVermittler": "false",
            "SearchHistorisch": "false",
            "SearchPhonetisch": "false",
        })
    if result is None or (result.find("GewerbeListe") is None and _text(result, "Returncode") != "OK"):
        raise GisaError("invalid_response", "GISA did not return a recognisable licence list.")

    matches: dict[int, GisaLicence] = {}
    unresolved = False
    for entry in result.findall("GewerbeListe/Gewerbe"):
        licence = _parse_licence(entry, reference_date)
        returned = PartnerIdentifiers(firmenbuch_number=licence.firmenbuch_number)
        identity = resolve_source_identity(requested, returned)
        if identity.status == "verified":
            matches[int(licence.gisa_number)] = licence
        elif licence.firmenbuch_number is None:
            unresolved = True
    if not matches:
        return [], unresolved

    pool = asyncio.Semaphore(5)

    async def lookup_details(summary: GisaLicence) -> GisaLicence:
        async with pool:
            try:
                licence = await _get_licence(client, api_key, summary.gisa_number, reference_date)
                if licence is None:
                    return summary.model_copy(update={"detail_error": "no_record"})
                if licence.firmenbuch_number and licence.firmenbuch_number.zfill(7) != firmenbuch_number.zfill(7):
                    return summary.model_copy(update={"detail_error": "identity_mismatch"})
                return licence.model_copy(update={
                    "company_name": licence.company_name or summary.company_name,
                    "firmenbuch_number": licence.firmenbuch_number or summary.firmenbuch_number,
                    "description": licence.description or summary.description,
                })
            except GisaError as exc:
                return summary.model_copy(update={"detail_error": exc.code})

    # Keep verified search summaries when individual detail calls run past the deadline.
    tasks = {asyncio.create_task(lookup_details(summary)): summary for summary in matches.values()}
    try:
        remaining = max(0.0, deadline - asyncio.get_running_loop().time())
        done, _ = await asyncio.wait(tasks, timeout=remaining)
        return [
            task.result() if task in done else summary.model_copy(update={"detail_error": "timeout"})
            for task, summary in tasks.items()
        ], unresolved
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def check_gisa(request: PartnerCheckInput, *, timeout: float = 10.0) -> PartnerSourceResult:
    identifier = request.gisa_number or request.firmenbuch_number
    if identifier is None:
        return missing_source_inputs(request)["GISA"]

    details = {"source_url": GISA_V2_URL, "lookup_identifier": identifier}
    api_key = os.getenv("GISA_API_KEY", "").strip()
    if not api_key:
        return PartnerSourceResult(
            source="GISA", status="unavailable", finding=None, checked_at=None, details=details,
            error=PartnerSourceError(code="api_key_not_configured", message="Set GISA_API_KEY in the backend."),
        )

    reference_date = datetime.now(ZoneInfo("Europe/Vienna")).date()
    deadline = asyncio.get_running_loop().time() + timeout
    unresolved = False
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            if request.gisa_number:
                async with asyncio.timeout_at(deadline):
                    licence = await _get_licence(client, api_key, request.gisa_number, reference_date)
                licences = [licence] if licence else []
            else:
                licences, unresolved = await _find_licences(client, api_key, identifier, reference_date, deadline)
    except (GisaError, TimeoutError) as exc:
        if isinstance(exc, TimeoutError) or exc.code == "timeout":
            message = (
                "GISA did not return the requested licence in time."
                if request.gisa_number else "GISA did not return the licence list in time."
            )
            error = PartnerSourceError(code="timeout", message=message)
        else:
            error = PartnerSourceError(code=exc.code, message=str(exc))
        return PartnerSourceResult(
            source="GISA", status="unavailable", finding=None, checked_at=datetime.now(timezone.utc),
            error=error, details=details,
        )

    if not licences:
        finding = "ambiguous_match" if unresolved else "no_record"
    elif any(licence.status == "inactive" for licence in licences):
        finding = "inactive"
    elif unresolved or any(licence.detail_error or licence.status == "unknown" for licence in licences):
        finding = "unknown"
    else:
        finding = "active"

    evidence = {**details, "licences": [licence.model_dump(mode="json") for licence in licences]}
    if request.gisa_number and licences:
        evidence["matched_identifiers"] = {
            # The provider encodes the number as an integer, so it may omit submitted leading zeros.
            "gisa_number": request.gisa_number,
            "firmenbuch_number": licences[0].firmenbuch_number,
        }
    return PartnerSourceResult(
        source="GISA", status="checked", finding=finding,
        checked_at=datetime.now(timezone.utc), details=evidence,
    )
