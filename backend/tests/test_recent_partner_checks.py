from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

from sqlmodel import select

from models import CombinedPartnerCheck, CombinedPartnerCheckSource, PartnerCheck
from partner_check_contract import PartnerSourceResult
from test_member_permissions import sign_in, team  # noqa: F401 - shared organisation fixture


def test_request_user_can_open_matching_check_or_run_fresh(client, session, team, monkeypatch):
    sign_in(client, team["request_user"])
    lookup = AsyncMock(return_value=True)

    async def bmf_unavailable(_):
        return PartnerSourceResult(
            source="BMF", status="unavailable", finding=None, checked_at=None,
            error={"code": "provider_error", "message": "fixture"},
        )

    from partner_check_service import SOURCE_ADAPTERS

    monkeypatch.setattr("partner_check_service.check_vat_number", lookup)
    monkeypatch.delenv("HFU_CALLER_UID", raising=False)
    monkeypatch.setitem(SOURCE_ADAPTERS, "BMF", bmf_unavailable)
    own_id = team["own_check"].id
    foreign_id = team["other_check"].id
    organization_id = team["request_user"].organization_id
    body = {"identifier": " atu 12345678 "}
    match = client.post("/partner-check/recent", json=body).json()["match"]
    assert match["id"] == own_id
    assert match["kind"] == "manual"
    assert client.get(f"/partner-checks/{own_id}").status_code == 403

    path = "/partner-check/recent/details"
    open_body = {**body, "kind": "manual", "id": own_id}
    saved = client.post(path, json=open_body)
    assert saved.status_code == 200
    assert saved.json()["sources"] == team["own_check"].sources
    assert client.post(path, json={**open_body, "id": foreign_id}).status_code == 404
    assert client.post(path, json={**open_body, "identifier": "ATU87654321"}).status_code == 404
    assert client.post(path, json={**open_body, "kind": "combined"}).status_code == 404
    lookup.assert_not_awaited()
    checks = select(PartnerCheck).where(PartnerCheck.organization_id == organization_id)
    assert len(session.exec(checks).all()) == 1

    fresh = client.post("/partner-check", json=body)
    assert fresh.status_code == 200
    assert fresh.json()["id"] != own_id
    lookup.assert_awaited_once_with("ATU12345678")
    assert len(session.exec(checks).all()) == 2
    assert session.get(PartnerCheck, fresh.json()["id"]).inputs == {"vat_number": "ATU12345678"}
    assert client.post("/partner-check/recent", json=body).json()["match"]["id"] == fresh.json()["id"]


def test_recent_lookup_ignores_old_future_and_other_organization_checks(client, session, team):
    sign_in(client, team["request_user"])
    now = datetime.now(timezone.utc)
    team["own_check"].checked_at = now - timedelta(hours=25)
    team["other_check"].identifier = team["own_check"].identifier
    team["other_check"].checked_at = now - timedelta(minutes=1)
    session.add(PartnerCheck(
        organization_id=team["request_user"].organization_id, initiated_by_user_id=team["request_user"].id,
        identifier=team["own_check"].identifier, checked_at=now + timedelta(hours=1), sources=[],
    ))
    session.commit()
    request = {"identifier": team["own_check"].identifier}
    assert client.post("/partner-check/recent", json=request).json() == {"match": None}
    assert client.post("/partner-check/recent/details", json={
        **request, "id": team["own_check"].id, "kind": "manual",
    }).status_code == 404
    assert client.post("/partner-check/recent", json={"identifier": "bad"}).status_code == 422
    sign_in(client, team["review_user"])
    assert client.post("/partner-check/recent", json=request).status_code == 403
    client.cookies.clear()
    assert client.post("/partner-check/recent", json=request).status_code == 401


def test_combined_match_uses_normalized_identifiers_and_preserves_evidence(client, session, team):
    sign_in(client, team["request_user"])
    team["own_check"].checked_at = datetime.now(timezone.utc) - timedelta(hours=1)
    team["own_check"].inputs = {"vat_number": "ATU12345678", "firmenbuch_number": "012345a"}
    check = CombinedPartnerCheck(
        id=uuid4(), organization_id=team["request_user"].organization_id,
        inputs={"vat_number": "atu 12345678", "firmenbuch_number": " 12345A "},
        completion="complete", overall_result="no_findings",
    )
    session.add(check)
    session.flush()
    session.add(CombinedPartnerCheckSource(
        check_id=check.id, source="VIES", position=0, status="checked", finding="valid",
        checked_at=check.checked_at, details={"evidence": "fixture"},
    ))
    session.commit()
    body = {"firmenbuch_number": " 012345A "}
    match = client.post("/partner-check/recent", json=body).json()["match"]
    assert match["kind"] == "combined"
    assert match["id"] == str(check.id)
    saved = client.post("/partner-check/recent/details", json={**body, "kind": match["kind"], "id": match["id"]})
    assert saved.status_code == 200
    assert saved.json()["sources"][0]["details"] == {"evidence": "fixture"}
    assert client.post("/partner-check/recent", json={
        **body, "identifier": "ATU87654321",
    }).json() == {"match": None}
