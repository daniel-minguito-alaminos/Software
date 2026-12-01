import asyncio
from datetime import datetime
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import httpx
import pytest

import firmenbuch
from partner_check_contract import PartnerCheckInput
from partner_check_service import run_source


REQUEST = PartnerCheckInput(firmenbuch_number="34160k")


@pytest.fixture
def provider(monkeypatch):
    async_client = httpx.AsyncClient
    monkeypatch.setenv("FIRMENBUCH_API_KEY", "local-test-key")

    def install(handler):
        def client(**kwargs):
            return async_client(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(firmenbuch.httpx, "AsyncClient", client)

    return install


def test_sends_authenticated_request_and_extracts_current_company(provider, firmenbuch_extract):
    def respond(request):
        assert request.method == "POST"
        assert str(request.url) == firmenbuch.SOURCE_URL
        assert request.headers["x-api-key"] == "local-test-key"
        assert request.headers["content-type"] == "application/soap+xml;charset=UTF-8"
        ns = {"soap": firmenbuch.SOAP_NS, "rq": firmenbuch.REQUEST_NS}
        envelope = ET.fromstring(request.content)
        extract = envelope.find("soap:Body/rq:AUSZUG_V2_REQUEST", ns)
        assert extract.findtext("rq:FNR", namespaces=ns) == "34160k"
        assert extract.findtext("rq:STICHTAG", namespaces=ns) == datetime.now(ZoneInfo("Europe/Vienna")).date().isoformat()
        assert extract.findtext("rq:UMFANG", namespaces=ns) == "Kurzinformation"
        return httpx.Response(200, text=firmenbuch_extract)

    provider(respond)
    result = asyncio.run(firmenbuch.check_firmenbuch(REQUEST))

    assert result.finding == "found"
    assert result.checked_at.utcoffset().total_seconds() == 0
    assert result.details["matched_identifiers"] == {"firmenbuch_number": "034160k"}
    assert result.details["reference_date"] == "2026-12-01"
    assert result.details["provider_checked_at"] == "2026-12-01T11:32:18+01:00"
    assert result.details["checksum"] == "SYNTHETIC"
    assert result.details["scope"] == "Kurzinformation"
    company = result.details["company"]
    assert company["company_name"] == "Example Construction GmbH"
    assert company["address"] == "Beispielstraße 5, 3500 Krems, AUT"
    assert company["registered_office"] == "Krems an der Donau"
    assert company["legal_form"] == "Gesellschaft mit beschränkter Haftung"
    assert company["representatives"] == [{
        "person_id": "A", "name": "Test Manager", "role_code": "GF",
        "role": "GESCHÄFTSFÜHRER/IN (handelsrechtlich)", "representation": "vertritt selbständig",
    }]


@pytest.mark.parametrize("number", ["034162 x", ""])
def test_unverified_number_returns_ambiguous_without_company_details(provider, firmenbuch_extract, number):
    provider(lambda _: httpx.Response(200, text=firmenbuch_extract.replace("034160 k", number)))
    result = asyncio.run(firmenbuch.check_firmenbuch(REQUEST))

    assert result.finding == "ambiguous_match"
    assert "company" not in result.details
    assert "matched_identifiers" not in result.details


def test_incomplete_extract_without_a_company_name_is_unavailable(provider, firmenbuch_extract):
    fixture = firmenbuch_extract.replace("Example Construction", "").replace(">GmbH<", "><")
    provider(lambda _: httpx.Response(200, text=fixture))
    result = asyncio.run(firmenbuch.check_firmenbuch(REQUEST))

    assert result.status == "unavailable"
    assert result.error.code == "invalid_response"


@pytest.mark.parametrize(("reason", "finding"), [
    ("Firma FN 034160 k wurde nicht gefunden.", "no_record"),
    ("Firma 61689w nicht gefunden.", None),
    ("Firmenbuchnummer ist ungültig!", None),
    ("Stichtag darf nicht in der Zukunft sein", None),
])
def test_distinguishes_explicit_no_record_from_other_soap_faults(provider, reason, finding):
    fault = f"""<s:Envelope xmlns:s="{firmenbuch.SOAP_NS}"><s:Body><s:Fault>
      <s:Code><s:Value>s:Receiver</s:Value></s:Code>
      <s:Reason><s:Text xml:lang="de">{reason}</s:Text></s:Reason>
    </s:Fault></s:Body></s:Envelope>"""
    provider(lambda _: httpx.Response(500, text=fault))
    result = asyncio.run(firmenbuch.check_firmenbuch(REQUEST))

    assert result.finding == finding
    if finding:
        assert result.status == "checked"
    else:
        assert result.error.code == "provider_error"


@pytest.mark.parametrize(("status", "code"), [
    (401, "invalid_api_key"), (403, "invalid_api_key"), (429, "rate_limited"),
    (404, "invalid_response"), (200, "invalid_response"),
])
def test_http_errors_and_unexpected_replies_are_unavailable(provider, status, code):
    provider(lambda _: httpx.Response(status, text="<html>Unexpected response</html>"))
    result = asyncio.run(firmenbuch.check_firmenbuch(REQUEST))

    assert result.status == "unavailable"
    assert result.error.code == code
    assert result.finding is None


def test_missing_number_and_missing_key_do_not_call_provider(provider, monkeypatch):
    provider(lambda _: pytest.fail("No network request should be sent"))
    missing = asyncio.run(firmenbuch.check_firmenbuch(PartnerCheckInput(vat_number="ATU12345678")))
    assert missing.status == "missing_input"
    assert missing.checked_at is None

    monkeypatch.delenv("FIRMENBUCH_API_KEY")
    result = asyncio.run(firmenbuch.check_firmenbuch(REQUEST))
    assert result.error.code == "api_key_not_configured"
    assert result.checked_at is None


@pytest.mark.parametrize(("enabled", "number", "key", "expected"), [
    ("true", "000000a", "", "firmenbuch_demo"),
    ("false", "000000a", "", "api_key_not_configured"),
    ("true", "34160k", "", "api_key_not_configured"),
    ("true", "000000a", "local-test-key", "invalid_api_key"),
])
def test_demo_is_opt_in_and_never_overrides_configured_key(provider, monkeypatch, enabled, number, key, expected):
    def respond(_request):
        assert key, "Demo mode must not contact the Firmenbuch service without a key"
        return httpx.Response(403)

    provider(respond)
    monkeypatch.setenv("FIRMENBUCH_DEMO_MODE", enabled)
    monkeypatch.setenv("FIRMENBUCH_API_KEY", key)
    result = asyncio.run(firmenbuch.check_firmenbuch(PartnerCheckInput(firmenbuch_number=number)))

    assert result.status == "unavailable"
    assert result.error.code == expected
    assert result.finding is None
    if expected == "firmenbuch_demo":
        assert result.checked_at is None
        assert result.details["company"]["company_name"] == "Demo Bau GmbH"
        assert "source_url" not in result.details


def test_source_deadline_keeps_identifier_evidence(monkeypatch):
    async def stalled(*args):
        await asyncio.sleep(5)

    monkeypatch.setenv("FIRMENBUCH_API_KEY", "local-test-key")
    monkeypatch.setattr(firmenbuch, "_fetch_extract", stalled)
    result = asyncio.run(run_source("Firmenbuch", REQUEST, firmenbuch.check_firmenbuch, 0.01))

    assert result.error.code == "timeout"
    assert result.details == {"lookup_identifier": "34160k"}
