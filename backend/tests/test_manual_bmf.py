from datetime import date

import httpx
import pytest

from auth_session import get_current_user
from main import app
from models import Organization, PartnerCheck, User


VAT_NUMBER = "ATU12345678"


@pytest.fixture
def signed_in_client(client, session):
    org = Organization(organization_number="BIZ46-WEB-ORG")
    session.add(org)
    session.flush()
    user = User(email="biz46-web@example.com", organization_id=org.id, is_verified=True)
    session.add(user)
    session.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    return client


@pytest.fixture(autouse=True)
def substitute_vies(monkeypatch):
    async def lookup(vat_number):
        assert vat_number == VAT_NUMBER
        return True

    monkeypatch.setattr("routers.partner_checks.check_vat_number", lookup)
    monkeypatch.delenv("HFU_CALLER_UID", raising=False)


def test_manual_check_returns_and_saves_bmf_finding(signed_in_client, monkeypatch):
    async def fetch():
        return (
            f"Name~Firmenbuch-Nr~UID-Nr.\nExample GmbH~123456a~{VAT_NUMBER}\n"
            "Stand: 30.11.2026 20:25:02\n"
        ).encode()

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)
    response = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER})

    assert response.status_code == 200
    result = response.json()
    assert result["sources"][0] == {"name": "VIES", "status": "checked", "valid": True}
    bmf = result["sources"][1]
    assert bmf["name"] == "BMF Fake Company List"
    assert bmf["status"] == "checked"
    assert bmf["finding"] == "confirmed_match"
    assert bmf["checked_at"]
    saved = signed_in_client.get(f"/partner-checks/{result['id']}")
    assert saved.status_code == 200
    assert saved.json()["sources"][1] == bmf


def test_bmf_failure_does_not_remove_vies_from_manual_check(signed_in_client, monkeypatch):
    async def fetch():
        raise httpx.ConnectError("BMF unavailable")

    monkeypatch.setattr("bmf.fetch_bmf_csv", fetch)
    response = signed_in_client.post("/partner-check", json={"identifier": VAT_NUMBER})

    assert response.status_code == 200
    assert response.json()["sources"][0]["valid"] is True
    assert response.json()["sources"][1]["status"] == "unavailable"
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
    async def bmf_unavailable():
        raise httpx.ConnectError("BMF unavailable")

    async def hfu_response(_payload, **_kwargs):
        return b"""<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
          <soap:Body><h:dienstgeberAbfragenResponse xmlns:h="http://AGHExternWS_3_0.extern_3_0.ws.agh.noegkk.sozvers.at/">
            <auftragnehmerRS><uid>ATU12345678</uid>
            <auftragnehmerName>Example &amp; Partner GmbH</auftragnehmerName>
            <auftragnehmerHauptanschrift>Example Street 1, 3500 Krems</auftragnehmerHauptanschrift>
            <hfuListeDgJN>N</hfuListeDgJN>
            <hfuListeEpuJN>J</hfuListeEpuJN></auftragnehmerRS>
          </h:dienstgeberAbfragenResponse></soap:Body></soap:Envelope>"""

    monkeypatch.setattr("bmf.fetch_bmf_csv", bmf_unavailable)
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
