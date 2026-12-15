import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from bmf import BMF_CSV_URL, BMF_RECORDS, check_bmf, parse_bmf_csv
from bmf_refresh import last_import_at, refresh_dataset, refresh_delay, save_dataset
from models import BmfDataset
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
def snapshot():
    return BmfDataset(
        imported_at=datetime.now(timezone.utc) - timedelta(hours=1),
        records=BMF_RECORDS.dump_python(parse_bmf_csv(SAMPLE_CSV), mode="json"),
    )


def test_parse_official_export_format():
    records = parse_bmf_csv(SAMPLE_CSV)

    assert len(records) == 3
    assert records[0].identifiers.company_name == "Müller Tiefbau GmbH"
    assert records[0].identifiers.firmenbuch_number == "001234a"
    assert records[0].publication_date == "01.04.2026"
    assert records[2].identifiers.vat_number is None


@pytest.mark.parametrize("identifiers", [{"vat_number": "ATU12345678"}, {"firmenbuch_number": "1234a"}])
def test_exact_identifier_confirms_match_without_company_name(snapshot, identifiers):
    request = PartnerCheckInput(**identifiers)
    result = asyncio.run(check_bmf(request, snapshot))

    assert "BMF" not in missing_source_inputs(request)
    assert result.status == "checked"
    assert result.finding == "confirmed_match"
    assert result.details["source_url"] == BMF_CSV_URL
    assert datetime.fromisoformat(result.details["dataset_imported_at"]) == snapshot.imported_at
    assert result.checked_at > snapshot.imported_at
    assert result.details["dataset_stale"] is False
    assert result.details["matches"][0]["match_basis"] == "exact_identifier"


@pytest.mark.parametrize("company_name", ["MÜLLER, TIEFBAU", "Müller Tiefbua"])
def test_name_based_candidates_are_possible_matches(snapshot, company_name):
    result = asyncio.run(check_bmf(PartnerCheckInput(company_name=company_name), snapshot))

    assert result.finding == "possible_match"
    assert len(result.details["matches"]) == 2
    assert "matched_identifiers" not in result.details


def test_conflicting_registrations_never_confirm_a_match(snapshot):
    request = PartnerCheckInput(vat_number="ATU12345678", firmenbuch_number="999999b")
    result = asyncio.run(check_bmf(request, snapshot))

    assert result.finding == "possible_match"
    assert result.details["matches"][0]["conflicting_fields"] == ["firmenbuch_number"]
    assert "matched_identifiers" not in result.details


def test_no_match_from_a_usable_list(snapshot):
    result = asyncio.run(check_bmf(PartnerCheckInput(company_name="Example Unrelated Shop"), snapshot))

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
def test_malformed_refresh_preserves_last_good_dataset(session, monkeypatch, content):
    engine = session.get_bind()
    imported_at = datetime.now(timezone.utc) - timedelta(hours=25)
    save_dataset(engine, parse_bmf_csv(SAMPLE_CSV), imported_at)

    async def fetch():
        return content

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)
    assert asyncio.run(refresh_dataset(engine)) is False
    assert last_import_at(engine) == imported_at

    result = asyncio.run(check_bmf(PartnerCheckInput(vat_number="ATU12345678"), session.get(BmfDataset, 1)))
    assert result.status == "checked"
    assert result.finding == "confirmed_match"
    assert result.details["dataset_stale"] is True
    assert datetime.fromisoformat(result.details["dataset_imported_at"]) == imported_at


def test_due_refresh_replaces_old_data_and_waits_until_next_day(session, monkeypatch):
    engine = session.get_bind()
    original = datetime.now(timezone.utc) - timedelta(days=2)
    save_dataset(engine, parse_bmf_csv(SAMPLE_CSV), original)

    async def fetch():
        return SAMPLE_CSV.replace(b"ATU12345678", b"ATU11111111")

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)
    assert asyncio.run(refresh_delay(engine)) == 24 * 60 * 60
    saved = session.get(BmfDataset, 1)
    assert last_import_at(engine) > original
    assert saved.records[0]["identifiers"]["vat_number"] == "ATU11111111"

    async def must_not_fetch():
        pytest.fail("A fresh dataset must not be fetched again")

    monkeypatch.setattr("bmf.fetch_bmf_csv", must_not_fetch)
    delay = asyncio.run(refresh_delay(engine))
    assert 23 * 60 * 60 < delay <= 24 * 60 * 60


def test_network_failure_leaves_bmf_unavailable_when_no_copy_exists(session, monkeypatch):
    async def fetch():
        raise httpx.ConnectError("provider unreachable")

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)
    assert asyncio.run(refresh_delay(session.get_bind())) == 60 * 60
    result = asyncio.run(check_bmf(PartnerCheckInput(company_name="Example GmbH"), session.get(BmfDataset, 1)))

    assert result.status == "unavailable"
    assert result.finding is None
    assert result.error.code == "dataset_missing"
    assert "dataset_imported_at" not in result.details


def test_corrupt_snapshot_is_not_treated_as_a_clean_result(snapshot):
    snapshot.records = [{"unexpected": "data"}]
    result = asyncio.run(check_bmf(PartnerCheckInput(vat_number="ATU12345678"), snapshot))
    assert result.status == "unavailable"
    assert result.error.code == "invalid_dataset"
