import asyncio
from datetime import date, datetime, timezone

import httpx
import pytest

from auth_session import get_current_user
from bmf_refresh import refresh_dataset
from main import app
from models import Organization, PartnerCheck, User
from partner_check_contract import PartnerSourceResult
from partner_check_service import SOURCE_ADAPTERS


VAT_NUMBER = "ATU12345678"


@pytest.fixture
def signed_in_client(client, session):
    org = Organization(organization_number="BIZ46-WEB-ORG")
    session.add(org)
    session.flush()
    user = User(email="biz46-web@example.com", organization_id=org.id, is_verified=True, role="org_admin")
    session.add(user)
    session.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    return client


@pytest.fixture(autouse=True)
def substitute_vies(monkeypatch):
    async def lookup(vat_number):
        assert vat_number == VAT_NUMBER
        return True

    monkeypatch.setattr("partner_check_service.check_vat_number", lookup)
    monkeypatch.delenv("HFU_CALLER_UID", raising=False)


def test_manual_check_returns_and_saves_bmf_finding(signed_in_client, session, monkeypatch):
    async def fetch():
        return (
            f"Name~Firmenbuch-Nr~UID-Nr.\nExample GmbH~123456a~{VAT_NUMBER}\n"
            "Stand: 30.11.2026 20:25:02\n"
        ).encode()

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)
    assert asyncio.run(refresh_dataset(session.get_bind()))
    response = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER})

    assert response.status_code == 200
    result = response.json()
    assert result["sources"][0]["source"] == "VIES"
    assert result["sources"][0]["checked_at"]
    assert result["sources"][0]["valid"] is True
    assert result["sources"][0]["finding"] == "valid"
    assert result["completion"] == "partial"
    assert result["overall_result"] == "review_required"
    assert result["sources"][-1]["status"] == "missing_input"
    bmf = result["sources"][1]
    assert bmf["name"] == "BMF Fake Company List"
    assert bmf["status"] == "checked"
    assert bmf["finding"] == "confirmed_match"
    assert bmf["checked_at"]
    assert bmf["details"]["dataset_imported_at"]
    assert bmf["details"]["dataset_stale"] is False
    saved = signed_in_client.get(f"/partner-checks/{result['id']}")
    assert saved.status_code == 200
    assert saved.json()["sources"][1] == bmf


def test_bmf_failure_does_not_remove_vies_from_manual_check(signed_in_client, monkeypatch):
    async def fetch():
        pytest.fail("Checks must use only the stored BMF dataset")

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)
    response = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER})

    assert response.status_code == 200
    assert response.json()["sources"][0]["valid"] is True
    assert response.json()["sources"][1]["status"] == "unavailable"
    assert response.json()["sources"][1]["error"]["code"] == "dataset_missing"
    hfu = response.json()["sources"][2]
    assert hfu["status"] == "unavailable"
    assert "hfu_details" not in hfu


def test_saved_checks_without_a_bmf_finding_are_still_readable(signed_in_client, session):
    user = app.dependency_overrides[get_current_user]()
    legacy = PartnerCheck(
        organization_id=user.organization_id,
        initiated_by_user_id=user.id,
        identifier=VAT_NUMBER,
        sources=[{"name": "BMF Fake Company List", "status": "not_implemented"}],
    )
    session.add(legacy)
    session.commit()

    response = signed_in_client.get(f"/partner-checks/{legacy.id}")

    assert response.status_code == 200
    assert response.json()["sources"] == [{"name": "BMF Fake Company List", "status": "not_implemented"}]


def test_manual_check_shows_hfu_and_preserves_the_result_in_history(signed_in_client, monkeypatch):
    async def hfu_response(_payload, **_kwargs):
        return b"""<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
          <soap:Body><h:dienstgeberAbfragenResponse xmlns:h="http://AGHExternWS_3_0.extern_3_0.ws.agh.noegkk.sozvers.at/">
            <auftragnehmerRS><uid>ATU12345678</uid>
            <auftragnehmerName>Example &amp; Partner GmbH</auftragnehmerName>
            <auftragnehmerHauptanschrift>Example Street 1, 3500 Krems</auftragnehmerHauptanschrift>
            <hfuListeDgJN>N</hfuListeDgJN>
            <hfuListeEpuJN>J</hfuListeEpuJN></auftragnehmerRS>
          </h:dienstgeberAbfragenResponse></soap:Body></soap:Envelope>"""

    monkeypatch.setenv("HFU_CALLER_UID", "ATU12345677")
    monkeypatch.setattr("hfu.fetch_hfu_response", hfu_response)
    response = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER})

    assert response.status_code == 200
    result = response.json()
    hfu = result["sources"][2]
    assert hfu["name"] == "HFU List"
    assert hfu["status"] == "checked"
    assert hfu["finding"] == "listed"
    assert hfu["checked_at"]
    details = hfu["hfu_details"]
    assert date.fromisoformat(details["reference_date"])
    assert details["company_name"] == "Example & Partner GmbH"
    assert details["company_address"] == "Example Street 1, 3500 Krems"
    assert details["employer_listed"] is False
    assert details["sole_proprietor_listed"] is True
    saved = signed_in_client.get(f"/partner-checks/{result['id']}")
    assert saved.status_code == 200
    assert saved.json()["sources"][2] == hfu


def test_manual_check_by_firmenbuch_number_saves_registration_and_licences(
    signed_in_client, monkeypatch, firmenbuch_extract,
):
    async def fb_response(number, _reference_date, _api_key):
        assert number == "34160k"
        return httpx.Response(200, text=firmenbuch_extract)

    async def gisa_lookup(request):
        assert request.firmenbuch_number == "34160k"
        assert request.vat_number is None
        return PartnerSourceResult(
            source="GISA", status="checked", finding="active", checked_at=datetime.now(timezone.utc),
            details={"licences": [{
                "gisa_number": "24028585",
                "company_name": "Example GmbH",
                "firmenbuch_number": "034160k",
                "description": "Construction",
                "status": "active",
                "responsible_person": {"first_name": "Test", "last_name": "Manager"},
            }]},
        )

    monkeypatch.setitem(SOURCE_ADAPTERS, "GISA", gisa_lookup)
    monkeypatch.setenv("FIRMENBUCH_API_KEY", "local-test-key")
    monkeypatch.setattr("firmenbuch._fetch_extract", fb_response)
    response = signed_in_client.post("/partner-check", json={"firmenbuch_number": " 34160K "})
    assert response.status_code == 200
    result = response.json()
    assert result["identifier"] == "34160k"
    assert result["sources"][0]["status"] == "missing_input"
    assert result["sources"][2]["status"] == "missing_input"
    firmenbuch, gisa = result["sources"][-2:]
    assert firmenbuch["finding"] == "found"
    assert firmenbuch["firmenbuch_details"]["company"]["representatives"][0]["person_id"] == "A"
    assert gisa["finding"] == "active"
    assert gisa["gisa_licences"][0]["description"] == "Construction"
    assert gisa["gisa_licences"][0]["responsible_person"]["last_name"] == "Manager"
    history = signed_in_client.get("/partner-checks")
    assert history.status_code == 200
    assert history.json()[0]["id"] == result["id"]
    saved = signed_in_client.get(f"/partner-checks/{result['id']}")
    assert saved.status_code == 200
    assert saved.json()["sources"][-2:] == [firmenbuch, gisa]


@pytest.mark.parametrize("inputs", [{}, {"firmenbuch_number": "wrong"}])
def test_manual_check_rejects_missing_or_malformed_identifiers(signed_in_client, inputs):
    response = signed_in_client.post("/partner-check", json=inputs)
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("adverse", "unavailable", "completion", "outcome"),
    [
        (False, False, "complete", "no_findings"),
        (True, False, "complete", "review_required"),
        (False, True, "partial", "inconclusive"),
        (True, True, "partial", "review_required"),
    ],
)
def test_manual_check_persists_shared_outcome_and_sources(
    signed_in_client, monkeypatch, adverse, unavailable, completion, outcome,
):
    findings = {
        "VIES": "invalid" if adverse else "valid", "BMF": "no_match",
        "HFU": "listed", "Firmenbuch": "found", "GISA": "active",
    }

    def lookup(source, finding):
        async def run(_):
            if source == "GISA" and unavailable:
                raise TimeoutError
            return PartnerSourceResult(
                source=source, status="checked", finding=finding,
                checked_at=datetime.now(timezone.utc),
            )
        return run

    for source, finding in findings.items():
        monkeypatch.setitem(SOURCE_ADAPTERS, source, lookup(source, finding))

    response = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER, "firmenbuch_number": "34160k"})
    assert response.status_code == 200
    check = response.json()
    assert (check["completion"], check["overall_result"]) == (completion, outcome)
    assert [row["source"] for row in check["sources"]] == list(findings)
    assert all(row["checked_at"] for row in check["sources"])
    if unavailable:
        assert check["sources"][-1]["error"]["code"] == "timeout"
    saved = signed_in_client.get(f"/partner-checks/{check['id']}")
    assert saved.json() == check
    assert [row["id"] for row in signed_in_client.get(
        "/partner-checks", params={"overall_result": outcome},
    ).json()] == [check["id"]]


@pytest.mark.parametrize("path", ["/partner-check/recent", "/partner-check"])
@pytest.mark.parametrize(
    ("body", "field_locations"),
    [
        ({}, {("body",)}),
        ({"identifier": "  ", "firmenbuch_number": ""}, {("body",)}),
        ({"identifier": "DE123456789", "firmenbuch_number": "34160k"}, {("body", "identifier")}),
        ({"identifier": VAT_NUMBER, "firmenbuch_number": "not-a-number"}, {("body", "firmenbuch_number")}),
        ({"identifier": "ATU123", "firmenbuch_number": "abc"}, {("body", "identifier"), ("body", "firmenbuch_number")}),
        ({"firmenbuch_number": "34160K"}, {("body", "firmenbuch_number")}),
    ],
)
def test_invalid_manual_identifiers_report_affected_fields(signed_in_client, monkeypatch, path, body, field_locations):
    async def must_not_run(_):
        pytest.fail("Malformed input must not reach any registry")

    for source in SOURCE_ADAPTERS:
        monkeypatch.setitem(SOURCE_ADAPTERS, source, must_not_run)

    response = signed_in_client.post(path, json=body)
    assert response.status_code == 422
    assert {tuple(issue["loc"]) for issue in response.json()["detail"]} == field_locations


@pytest.mark.parametrize("body", [
    {"identifier": " atu 12345678 ", "firmenbuch_number": " "},
    {"identifier": "", "firmenbuch_number": " 34160K "},
    {"identifier": VAT_NUMBER, "firmenbuch_number": "34160k"},
])
def test_manual_preview_accepts_one_or_both_identifiers(signed_in_client, body):
    response = signed_in_client.post("/partner-check/recent", json=body)
    assert response.status_code == 200
    assert response.json() == {"match": None}
