import asyncio
from datetime import date
from xml.etree import ElementTree as ET

import httpx
import pytest

from hfu import DEFAULT_HFU_URL, OPERATION_NS, SOAP_NS, build_hfu_request, check_hfu
from partner_check_contract import PartnerCheckInput
from partner_check_service import run_source


CALLER_UID = "ATU12345678"
CONTRACTOR_UID = "ATU12345675"


def soap_response(record):
    return (
        f'<soap:Envelope xmlns:soap="{SOAP_NS}" xmlns:h="{OPERATION_NS}">'
        f"<soap:Body><h:dienstgeberAbfragenResponse>{record}</h:dienstgeberAbfragenResponse>"
        "</soap:Body></soap:Envelope>"
    ).encode()


def make_record(employer, sole_proprietor, uid=CONTRACTOR_UID):
    return (
        f"<auftragnehmerRS><uid>{uid}</uid><hfuListeDgJN>{employer}</hfuListeDgJN>"
        f"<hfuListeEpuJN>{sole_proprietor}</hfuListeEpuJN></auftragnehmerRS>"
    )


def test_request_matches_the_provider_v3_contract():
    envelope = ET.fromstring(build_hfu_request(CALLER_UID, CONTRACTOR_UID, date(2014, 7, 1)))
    operation = envelope.find(f"{{{SOAP_NS}}}Body/{{{OPERATION_NS}}}dienstgeberAbfragen")

    assert operation.findtext("uidAuftraggeber") == CALLER_UID
    assert operation.findtext("stichtag") == "2014-07-01"
    assert operation.findtext("auftragnehmerRQ/uidAuftragnehmer") == CONTRACTOR_UID


@pytest.mark.parametrize("configured_url", [None, "https://example.test/hfu"])
def test_same_caller_uid_is_used_for_different_partners(monkeypatch, configured_url):
    calls = []

    async def fetch(payload, *, url):
        operation = ET.fromstring(payload).find(f"{{{SOAP_NS}}}Body/{{{OPERATION_NS}}}dienstgeberAbfragen")
        caller = operation.findtext("uidAuftraggeber")
        partner = operation.findtext("auftragnehmerRQ/uidAuftragnehmer")
        calls.append((url, caller, partner))
        return soap_response(make_record("N", "N", uid=partner))

    monkeypatch.setenv("HFU_CALLER_UID", "atu 1234 5678")
    if configured_url is None:
        monkeypatch.delenv("HFU_URL", raising=False)
    else:
        monkeypatch.setenv("HFU_URL", configured_url)
    monkeypatch.setattr("hfu.fetch_hfu_response", fetch)

    partners = (CONTRACTOR_UID, "ATU12345676")
    expected_url = configured_url or DEFAULT_HFU_URL
    for partner in partners:
        result = asyncio.run(check_hfu(PartnerCheckInput(vat_number=partner)))
        assert result.status == "checked"
        assert result.details["lookup_identifier"] == partner
        assert result.details["source_url"] == expected_url

    assert calls == [(expected_url, CALLER_UID, partner) for partner in partners]


@pytest.mark.parametrize("employer,sole_proprietor,finding", [("J", "N", "listed"), ("N", "J", "listed"), ("N", "N", "not_listed")])
def test_provider_membership_flags(monkeypatch, employer, sole_proprietor, finding):
    async def fetch(_payload, **_kwargs):
        return soap_response(make_record(employer, sole_proprietor))

    monkeypatch.setenv("HFU_CALLER_UID", CALLER_UID)
    monkeypatch.setattr("hfu.fetch_hfu_response", fetch)
    result = asyncio.run(check_hfu(PartnerCheckInput(vat_number=CONTRACTOR_UID)))

    assert result.status == "checked"
    assert result.finding == finding
    assert result.checked_at is not None
    assert result.details["lookup_identifier"] == CONTRACTOR_UID
    assert date.fromisoformat(result.details["reference_date"]).isoformat() == result.details["reference_date"]
    assert result.details["employer_listed"] is (employer == "J")
    assert result.details["sole_proprietor_listed"] is (sole_proprietor == "J")
    assert "company_name" not in result.details
    assert "company_address" not in result.details


@pytest.mark.parametrize("case", [{"company_name": "Example GmbH"}, {"vat_number": "DE123456789"}])
def test_missing_austrian_partner_uid_skips_the_provider(monkeypatch, case):
    async def fetch(_payload, **_kwargs):
        pytest.fail("No request should be sent without an Austrian partner UID")

    monkeypatch.setattr("hfu.fetch_hfu_response", fetch)
    result = asyncio.run(check_hfu(PartnerCheckInput(**case)))

    assert result.status == "missing_input"


def test_missing_caller_uid_is_unavailable_without_a_lookup(monkeypatch):
    async def fetch(_payload, **_kwargs):
        pytest.fail("No request should be sent without the configured caller UID")

    monkeypatch.delenv("HFU_CALLER_UID", raising=False)
    monkeypatch.setattr("hfu.fetch_hfu_response", fetch)
    result = asyncio.run(check_hfu(PartnerCheckInput(vat_number=CONTRACTOR_UID)))

    assert result.status == "unavailable"
    assert result.error.code == "caller_not_configured"
    assert result.checked_at is None


@pytest.mark.parametrize(
    "content",
    [
        b"<html>invalid",
        soap_response(""),
        soap_response(make_record("", "N")),
        soap_response(make_record("N", "N", uid="ATU12345676")),
        soap_response(make_record("N", "N") * 2),
    ],
)
def test_unverifiable_results_cannot_mean_not_listed(monkeypatch, content):
    async def fetch(_payload, **_kwargs):
        return content

    monkeypatch.setenv("HFU_CALLER_UID", CALLER_UID)
    monkeypatch.setattr("hfu.fetch_hfu_response", fetch)
    result = asyncio.run(check_hfu(PartnerCheckInput(vat_number=CONTRACTOR_UID)))

    assert result.status == "unavailable"
    assert result.finding is None
    assert result.error.code == "invalid_response"


@pytest.mark.parametrize("fault", [False, True])
def test_provider_failures_are_reported(monkeypatch, fault):
    async def fetch(_payload, **_kwargs):
        if not fault:
            raise httpx.ConnectError("provider unavailable")
        return f'<s:Envelope xmlns:s="{SOAP_NS}"><s:Body><s:Fault /></s:Body></s:Envelope>'.encode()

    monkeypatch.setenv("HFU_CALLER_UID", CALLER_UID)
    monkeypatch.setattr("hfu.fetch_hfu_response", fetch)
    result = asyncio.run(check_hfu(PartnerCheckInput(vat_number=CONTRACTOR_UID)))

    assert result.status == "unavailable"
    assert result.finding is None
    assert result.error.code == "provider_error"


def test_timeout_leaves_the_result_unavailable(monkeypatch):
    async def fetch(_payload, **_kwargs):
        await asyncio.Event().wait()

    monkeypatch.setenv("HFU_CALLER_UID", CALLER_UID)
    monkeypatch.setattr("hfu.fetch_hfu_response", fetch)
    request = PartnerCheckInput(vat_number=CONTRACTOR_UID)
    result = asyncio.run(run_source("HFU", request, check_hfu, 0.01))

    assert result.status == "unavailable"
    assert result.error.code == "timeout"
    assert result.details == {"lookup_identifier": CONTRACTOR_UID}
