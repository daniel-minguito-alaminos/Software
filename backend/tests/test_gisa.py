import asyncio
from xml.etree import ElementTree as ET

import httpx
import pytest

import gisa
from gisa import GISA_NS, GISA_V2_URL, SOAP_NS, check_gisa
from partner_check_contract import PartnerCheckInput
from partner_check_service import SOURCE_ADAPTERS, run_source


def soap_response(operation, payload):
    return (
        f'<s:Envelope xmlns:s="{SOAP_NS}" xmlns:g="{GISA_NS}"><s:Body>'
        f'<g:{operation}Response><g:{operation}Result>{payload}</g:{operation}Result>'
        f'</g:{operation}Response></s:Body></s:Envelope>'
    )


def licence(number, firmenbuch="034160k", attributes="", manager=""):
    holder = ""
    if firmenbuch:
        holder = (
            "<InhaberDaten><Inhaber><JurPerson>"
            f"<Firmenname>Example GmbH</Firmenname><FBNummer>{firmenbuch}</FBNummer>"
            "</JurPerson></Inhaber></InhaberDaten>"
        )
    return (
        f"<Gewerbe><GISAZahl>{number}</GISAZahl>"
        "<BerechtigungDaten><Berechtigung><Wortlaut>Construction</Wortlaut>"
        f"{attributes}</Berechtigung></BerechtigungDaten>{holder}{manager}</Gewerbe>"
    )


@pytest.fixture
def mock_gisa(monkeypatch):
    monkeypatch.setenv("GISA_API_KEY", "example-test-key")
    client_class = httpx.AsyncClient

    def install(handler):
        requests = []

        def respond(request):
            root = ET.fromstring(request.content)
            operation = root.find(f"{{{SOAP_NS}}}Body")[0]
            name = operation.tag.removeprefix(f"{{{GISA_NS}}}")
            assert str(request.url) == GISA_V2_URL
            assert request.headers["SOAPAction"] == f'"{GISA_NS}/IGisaPublic/{name}"'
            fields = {child.tag: child.text for child in operation.find(f"{{{GISA_NS}}}input")}
            assert fields.pop("Apikey") == "example-test-key"
            requests.append((name, fields))
            return handler(name, fields)

        transport = httpx.MockTransport(respond)
        monkeypatch.setattr("gisa.httpx.AsyncClient", lambda **kwargs: client_class(transport=transport, **kwargs))
        return requests

    return install


def test_company_search_returns_its_licences_and_available_responsible_person(mock_gisa):
    active = "<RechtswirksamAb>2020-01-01T00:00:00</RechtswirksamAb><Ruhend><IstRuhend>false</IstRuhend></Ruhend>"
    manager = (
        "<GeschaeftsfuehrerDaten><Geschaeftsfuehrer><NatPerson>"
        "<Vorname>Test</Vorname><Familienname>Manager</Familienname>"
        "</NatPerson></Geschaeftsfuehrer></GeschaeftsfuehrerDaten>"
    )

    def respond(operation, fields):
        if operation == "SearchPersonJur":
            assert fields == {
                "Firmenbuchnummer": "034160k", "SearchAuslVermittler": "false",
                "SearchHistorisch": "false", "SearchPhonetisch": "false",
            }
            records = licence("10000001") + licence("10000002") + licence("10000003", "123456a")
            return httpx.Response(200, text=soap_response(operation, f"<GewerbeListe>{records}</GewerbeListe>"))
        number = fields["GISAZahl"]
        record = licence(number, attributes=active, manager=manager if number == "10000001" else "")
        return httpx.Response(200, text=soap_response(operation, record))

    calls = mock_gisa(respond)
    result = asyncio.run(check_gisa(PartnerCheckInput(firmenbuch_number="34160k")))
    assert SOURCE_ADAPTERS["GISA"] is check_gisa
    assert result.finding == "active"
    assert result.details["lookup_identifier"] == "34160k"
    records = result.details["licences"]
    assert {record["gisa_number"] for record in records} == {"10000001", "10000002"}
    assert records[0]["responsible_person"] == {"first_name": "Test", "last_name": "Manager"}
    assert records[1]["responsible_person"] is None
    assert {fields["GISAZahl"] for method, fields in calls[1:] if method == "GetGewerbeV2"} == {
        "10000001", "10000002",
    }


@pytest.mark.parametrize(
    ("payload", "finding", "error"),
    [
        ("<GewerbeListe/>", "no_record", None),
        (f'<GewerbeListe>{licence("10000001", "")}</GewerbeListe>', "ambiguous_match", None),
        ("", None, "invalid_response"),
        ("<Returncode>ERROR</Returncode><MeldungListe><Meldung><Code>300</Code></Meldung></MeldungListe>",
         None, "invalid_api_key"),
    ],
)
def test_company_search_handles_empty_uncertain_and_failed_lookups(mock_gisa, payload, finding, error):
    calls = mock_gisa(lambda operation, _: httpx.Response(200, text=soap_response(operation, payload)))
    result = asyncio.run(check_gisa(PartnerCheckInput(firmenbuch_number="34160k")))
    assert result.finding == finding
    assert (result.error.code if result.error else None) == error
    assert len(calls) == 1


def test_direct_lookup_leaves_missing_status_and_person_unknown(mock_gisa):
    calls = mock_gisa(lambda operation, _: httpx.Response(200, text=soap_response(operation, licence("12"))))
    result = asyncio.run(run_source("GISA", PartnerCheckInput(gisa_number="0012"), check_gisa, 1))
    assert calls == [("GetGewerbeV2", {"GISAZahl": "0012"})]
    assert result.finding == "unknown"
    assert result.details["licences"][0]["responsible_person"] is None


def test_direct_lookup_reports_conflicting_firmenbuch_number(mock_gisa):
    mock_gisa(lambda operation, _: httpx.Response(200, text=soap_response(operation, licence("12", "999999b"))))
    result = asyncio.run(run_source(
        "GISA", PartnerCheckInput(gisa_number="12", firmenbuch_number="34160k"), check_gisa, 1,
    ))
    assert result.status == "unavailable"
    assert result.error.code == "identity_mismatch"


@pytest.mark.parametrize("detail_error", ["provider_error", "timeout"])
def test_failed_detail_lookup_keeps_confirmed_search_record(mock_gisa, detail_error):
    def respond(operation, _):
        if operation == "GetGewerbeV2":
            if detail_error == "timeout":
                raise httpx.ReadTimeout("GISA timed out")
            return httpx.Response(503)
        return httpx.Response(200, text=soap_response(operation, f'<GewerbeListe>{licence("12")}</GewerbeListe>'))

    mock_gisa(respond)
    result = asyncio.run(check_gisa(PartnerCheckInput(firmenbuch_number="34160k")))
    assert result.finding == "unknown"
    assert result.details["licences"][0]["detail_error"] == detail_error


def test_direct_lookup_returns_no_record_for_gisa_code_1000(mock_gisa):
    payload = "<Returncode>ERROR</Returncode><MeldungListe><Meldung><Code>1000</Code></Meldung></MeldungListe>"
    mock_gisa(lambda operation, _: httpx.Response(200, text=soap_response(operation, payload)))
    result = asyncio.run(check_gisa(PartnerCheckInput(gisa_number="12")))
    assert result.finding == "no_record"
    assert result.details["licences"] == []


def test_source_deadline_keeps_verified_licences_when_one_detail_is_slow(mock_gisa, monkeypatch):
    def respond(operation, fields):
        if operation == "SearchPersonJur":
            records = licence("10000001") + licence("10000002")
            return httpx.Response(200, text=soap_response(operation, f"<GewerbeListe>{records}</GewerbeListe>"))
        active = (
            "<RechtswirksamAb>2020-01-01T00:00:00</RechtswirksamAb>"
            "<Ruhend><IstRuhend>false</IstRuhend></Ruhend>"
        )
        return httpx.Response(200, text=soap_response(operation, licence(fields["GISAZahl"], attributes=active)))

    mock_gisa(respond)
    original_detail = gisa._get_licence
    cancelled = []

    async def lookup(client, api_key, number, reference_date):
        if number == "10000001":
            return await original_detail(client, api_key, number, reference_date)
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.append(number)

    monkeypatch.setattr("gisa._get_licence", lookup)
    result = asyncio.run(run_source(
        "GISA", PartnerCheckInput(firmenbuch_number="34160k"), check_gisa, timeout=0.1,
    ))
    assert result.status == "checked"
    assert result.finding == "unknown"
    ready, slow = result.details["licences"]
    assert ready["gisa_number"] == "10000001"
    assert ready["status"] == "active"
    assert slow["gisa_number"] == "10000002"
    assert slow["status"] == "unknown"
    assert slow["detail_error"] == "timeout"
    assert cancelled == ["10000002"]


@pytest.mark.parametrize(
    ("inputs", "timed_out_item"),
    [
        ({"firmenbuch_number": "34160k"}, "licence list"),
        ({"gisa_number": "10000001"}, "requested licence"),
    ],
)
def test_timeout_before_first_response_identifies_the_step(mock_gisa, monkeypatch, inputs, timed_out_item):
    mock_gisa(lambda *_: pytest.fail("No network calls should be sent"))

    async def hung_request(*_):
        await asyncio.Event().wait()

    monkeypatch.setattr("gisa._call_gisa", hung_request)
    result = asyncio.run(run_source("GISA", PartnerCheckInput(**inputs), check_gisa, timeout=0.02))
    assert result.status == "unavailable"
    assert result.error.code == "timeout"
    assert timed_out_item in result.error.message
