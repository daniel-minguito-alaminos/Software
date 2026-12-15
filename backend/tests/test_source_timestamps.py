"""BIZ-68: each registry result shows when it was checked and, for cached datasets, when the data was retrieved."""

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from auth_session import get_current_user
from main import app
from models import Organization, User
from partner_check_contract import PartnerSourceError, PartnerSourceResult


VAT_NUMBER = "ATU12345678"
# Fixed, clearly different times so each assertion shows which value ended up where.
BMF_CHECKED_AT = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)
BMF_DATASET_RETRIEVED_AT = datetime(2026, 12, 15, 6, 0, tzinfo=timezone.utc)
HFU_ATTEMPTED_AT = datetime(2026, 12, 15, 9, 31, tzinfo=timezone.utc)


def missing_input(source):
    return PartnerSourceResult(
        source=source, status="missing_input", finding=None, checked_at=None,
        error=PartnerSourceError(code="missing_input", message="Required identifier not provided."),
    )


async def vies_valid(_vat_number):
    return True


async def bmf_checked_from_cached_dataset(_request):
    return PartnerSourceResult(
        source="BMF", status="checked", finding="no_match", checked_at=BMF_CHECKED_AT,
        details={"dataset_retrieved_at": BMF_DATASET_RETRIEVED_AT.isoformat(), "matches": []},
    )


async def hfu_unavailable(_request):
    return PartnerSourceResult(
        source="HFU", status="unavailable", finding=None, checked_at=HFU_ATTEMPTED_AT,
        error=PartnerSourceError(code="timeout", message="The source did not respond in time."),
    )


async def firmenbuch_missing_input(_request):
    return missing_input("Firmenbuch")


async def gisa_missing_input(_request):
    return missing_input("GISA")


@pytest.fixture
def signed_in_client(client, session):
    org = Organization(organization_number="BIZ68-WEB-ORG")
    session.add(org)
    session.flush()
    user = User(email="biz68-web@example.com", organization_id=org.id, is_verified=True)
    session.add(user)
    session.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    return client


@pytest.fixture(autouse=True)
def substitute_sources(monkeypatch):
    # No test in this file contacts a real registry.
    monkeypatch.setattr("routers.partner_checks.check_vat_number", vies_valid)
    monkeypatch.setattr("routers.partner_checks.check_bmf", bmf_checked_from_cached_dataset)
    monkeypatch.setattr("routers.partner_checks.check_hfu", hfu_unavailable)
    monkeypatch.setattr("routers.partner_checks.check_firmenbuch", firmenbuch_missing_input)
    monkeypatch.setattr("routers.partner_checks.check_gisa", gisa_missing_input)


def by_name(result):
    return {source["name"]: source for source in result["sources"]}


def parse(value):
    return datetime.fromisoformat(value)


def timestamps(result):
    return {
        source["name"]: (source.get("checked_at"), source.get("reference_data_retrieved_at"))
        for source in result["sources"]
    }


# a) A live lookup records when it ran and has no cached reference data.
def test_live_source_has_check_time_and_no_reference_data(signed_in_client):
    before = datetime.now(timezone.utc)
    response = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER})
    after = datetime.now(timezone.utc)

    assert response.status_code == 200
    vies = by_name(response.json())["VIES"]
    assert vies["status"] == "checked"
    assert before <= parse(vies["checked_at"]) <= after
    assert "reference_data_retrieved_at" not in vies


# b) A check against a cached dataset keeps the retrieval time separate from the check time.
def test_bmf_reference_data_time_is_separate_from_check_time(signed_in_client):
    response = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER})

    assert response.status_code == 200
    bmf = by_name(response.json())["BMF Fake Company List"]
    assert bmf["status"] == "checked"
    assert parse(bmf["checked_at"]) == BMF_CHECKED_AT
    assert parse(bmf["reference_data_retrieved_at"]) == BMF_DATASET_RETRIEVED_AT
    assert bmf["checked_at"] != bmf["reference_data_retrieved_at"]


# c) Failed or skipped lookups are never reported as checked.
def test_unavailable_and_missing_sources_are_not_reported_as_checked(signed_in_client, monkeypatch):
    async def vies_down(_vat_number):
        raise HTTPException(status_code=503, detail="VIES unavailable")

    async def bmf_download_failed(_request):
        return PartnerSourceResult(
            source="BMF", status="unavailable", finding=None, checked_at=BMF_CHECKED_AT,
            error=PartnerSourceError(code="provider_error", message="The official BMF list could not be downloaded."),
        )

    monkeypatch.setattr("routers.partner_checks.check_vat_number", vies_down)
    monkeypatch.setattr("routers.partner_checks.check_bmf", bmf_download_failed)
    before = datetime.now(timezone.utc)
    response = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER})
    after = datetime.now(timezone.utc)

    assert response.status_code == 200
    sources = by_name(response.json())
    # Unavailable: the attempt time is kept, but the status is not "checked".
    assert sources["VIES"]["status"] == "unavailable"
    assert before <= parse(sources["VIES"]["checked_at"]) <= after
    assert sources["HFU List"]["status"] == "unavailable"
    assert parse(sources["HFU List"]["checked_at"]) == HFU_ATTEMPTED_AT
    # BMF could not download its list, so there is no retrieval time.
    assert sources["BMF Fake Company List"]["status"] == "unavailable"
    assert "reference_data_retrieved_at" not in sources["BMF Fake Company List"]
    # Missing input: no lookup ran, so there is no timestamp at all.
    for name in ("Firmenbuch", "GISA"):
        assert sources[name]["status"] == "missing_input"
        assert "checked_at" not in sources[name]
        assert "reference_data_retrieved_at" not in sources[name]


def test_vies_without_vat_number_has_no_timestamp(signed_in_client):
    response = signed_in_client.post("/partner-check", json={"firmenbuch_number": "34160k"})

    assert response.status_code == 200
    vies = by_name(response.json())["VIES"]
    assert vies["status"] == "missing_input"
    assert "checked_at" not in vies


# d) Reopening a saved check returns the stored timestamps; nothing is looked up again.
def test_reopening_a_saved_check_returns_the_saved_timestamps(signed_in_client, monkeypatch):
    created = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER})
    assert created.status_code == 200
    saved = created.json()

    async def must_not_be_called(*_args):
        raise AssertionError("Reopening a saved check must not run a new lookup.")

    for name in ("check_vat_number", "check_bmf", "check_hfu", "check_firmenbuch", "check_gisa"):
        monkeypatch.setattr(f"routers.partner_checks.{name}", must_not_be_called)

    first = signed_in_client.get(f"/partner-checks/{saved['id']}")
    second = signed_in_client.get(f"/partner-checks/{saved['id']}")

    assert first.status_code == second.status_code == 200
    assert timestamps(first.json()) == timestamps(saved)
    assert timestamps(second.json()) == timestamps(saved)
    # The compared values are real timestamps, not two empty values that happen to match.
    bmf_checked_at, bmf_retrieved_at = timestamps(first.json())["BMF Fake Company List"]
    assert parse(bmf_checked_at) == BMF_CHECKED_AT
    assert parse(bmf_retrieved_at) == BMF_DATASET_RETRIEVED_AT
    assert timestamps(first.json())["VIES"][0] is not None
