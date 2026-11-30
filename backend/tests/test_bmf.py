import asyncio
from datetime import datetime

import httpx
import pytest

from bmf import BMF_CSV_URL, check_bmf, parse_bmf_csv
from partner_check_contract import PartnerCheckInput
from partner_check_identifiers import missing_source_inputs


SAMPLE_CSV = (
    "Name~ Anschrift~ Veröffentlichung~ Rechtskraft Bescheid~ Zeitpunkt als Scheinunternehmen~ "
    "Geburts-Datum~ Firmenbuch-Nr~ UID-Nr.~ Kennziffer des UR \r\n"
    "Müller Tiefbau GmbH~ Teststraße 1~01.04.2026~01.04.2026~~ignored~001234a~ATU12345678~ignored\r\n"
    "Müller Tiefbau OG~ Teststraße 2~01.05.2026~01.05.2026~~~~~\r\n"
    "Andere Firma GmbH~ Teststraße 3~02.05.2026~02.05.2026~~~~ATU87654321-A~\r\n"
    " \r\nStand:  30.11.2026 20:25:02\r\n"
).encode("cp1252")


@pytest.fixture
def bmf_csv(monkeypatch):
    async def fetch():
        return SAMPLE_CSV

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)


def test_parse_official_export_format():
    records = parse_bmf_csv(SAMPLE_CSV)

    assert len(records) == 3
    assert records[0].identifiers.company_name == "Müller Tiefbau GmbH"
    assert records[0].identifiers.firmenbuch_number == "001234a"
    assert records[0].publication_date == "01.04.2026"
    assert records[2].identifiers.vat_number is None


@pytest.mark.parametrize("identifiers", [{"vat_number": "ATU12345678"}, {"firmenbuch_number": "1234a"}])
def test_exact_identifier_confirms_match_without_company_name(bmf_csv, identifiers):
    request = PartnerCheckInput(**identifiers)
    result = asyncio.run(check_bmf(request))

    assert "BMF" not in missing_source_inputs(request)
    assert result.status == "checked"
    assert result.finding == "confirmed_match"
    assert result.details["source_url"] == BMF_CSV_URL
    assert datetime.fromisoformat(result.details["dataset_retrieved_at"]) == result.checked_at
    assert result.details["matches"][0]["match_basis"] == "exact_identifier"


@pytest.mark.parametrize("company_name", ["MÜLLER, TIEFBAU", "Müller Tiefbua"])
def test_name_based_candidates_are_possible_matches(bmf_csv, company_name):
    result = asyncio.run(check_bmf(PartnerCheckInput(company_name=company_name)))

    assert result.finding == "possible_match"
    assert len(result.details["matches"]) == 2
    assert "matched_identifiers" not in result.details


def test_conflicting_registrations_never_confirm_a_match(bmf_csv):
    request = PartnerCheckInput(vat_number="ATU12345678", firmenbuch_number="999999b")
    result = asyncio.run(check_bmf(request))

    assert result.finding == "possible_match"
    assert result.details["matches"][0]["conflicting_fields"] == ["firmenbuch_number"]
    assert "matched_identifiers" not in result.details


def test_no_match_from_a_usable_list(bmf_csv):
    result = asyncio.run(check_bmf(PartnerCheckInput(company_name="Example Unrelated Shop")))

    assert result.status == "checked"
    assert result.finding == "no_match"
    assert result.details["matches"] == []


@pytest.mark.parametrize(
    "content",
    [
        b"<html>Service temporarily unavailable</html>",
        b"Name~Firmenbuch-Nr~UID-Nr.\r\nStand: 30.11.2026 20:25:02\r\n",
        b"Name~Firmenbuch-Nr~UID-Nr.\r\nBroken row~ATU12345678\r\n",
        b"Name~Firmenbuch-Nr~UID-Nr.\r\nExample~123456a~ATU12345678\r\n",
    ],
)
def test_missing_or_malformed_export_is_unavailable(monkeypatch, content):
    async def fetch():
        return content

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)
    result = asyncio.run(check_bmf(PartnerCheckInput(company_name="Example GmbH")))

    assert result.status == "unavailable"
    assert result.finding is None
    assert result.error.code == "invalid_dataset"


def test_network_failure_is_unavailable(monkeypatch):
    async def fetch():
        raise httpx.ConnectError("provider unreachable")

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)
    result = asyncio.run(check_bmf(PartnerCheckInput(company_name="Example GmbH")))

    assert result.status == "unavailable"
    assert result.finding is None
    assert result.error.code == "provider_error"
