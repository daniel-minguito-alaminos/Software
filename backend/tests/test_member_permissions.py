from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

import pytest
from sqlalchemy import text

from auth_session import SESSION_COOKIE_NAME, create_access_token
from models import ApiToken, CombinedPartnerCheck, CombinedPartnerCheckSource, Organization, PartnerCheck, User


def sign_in(client, user):
    client.cookies.set(
        SESSION_COOKIE_NAME, create_access_token(user.id, user.session_version),
        domain="testserver.local", path="/",
    )


@pytest.fixture
def team(session):
    session.exec(text("PRAGMA foreign_keys=ON"))
    local = Organization(organization_number="LOCAL")
    foreign = Organization(organization_number="FOREIGN")
    session.add_all([local, foreign])
    session.flush()

    def user(name, role, organization):
        member = User(
            email=f"{name}@example.com", role=role, organization_id=organization,
            is_verified=True, supabase_user_id=uuid4(),
        )
        session.add(member)
        return member

    accounts = {
        "org_admin": user("admin", "org_admin", local.id),
        "request_user": user("request", "request_user", local.id),
        "review_user": user("review", "review_user", local.id),
        "super_admin": user("super", "super_admin", None),
        "outsider": user("outsider", "review_user", foreign.id),
        "other_admin": user("other-admin", "org_admin", foreign.id),
    }
    session.flush()
    accounts["own_check"] = PartnerCheck(
        organization_id=local.id, initiated_by_user_id=accounts["request_user"].id,
        identifier="ATU12345678", sources=[{"name": "VIES", "status": "checked", "valid": True}],
    )
    accounts["other_check"] = PartnerCheck(
        organization_id=foreign.id, initiated_by_user_id=accounts["outsider"].id,
        identifier="ATU87654321", sources=[],
    )
    session.add_all([accounts["own_check"], accounts["other_check"]])
    session.commit()
    return accounts


@pytest.mark.parametrize(
    ("role", "run", "review", "members", "system", "tokens", "delete"),
    [
        ("org_admin", 200, 200, 200, 403, 200, 204),
        ("request_user", 200, 403, 403, 403, 403, 403),
        ("review_user", 403, 200, 403, 403, 403, 403),
        ("super_admin", 403, 403, 403, 200, 403, 403),
        (None, 401, 401, 401, 401, 401, 401),
    ],
)
def test_permission_matrix(client, team, monkeypatch, role, run, review, members, system, tokens, delete):
    async def lookup(_):
        return True

    monkeypatch.setattr("main.check_vat_number", lookup)
    if role:
        sign_in(client, team[role])

    assert client.post("/checks/vat", json={"vat_number": "ATU12345678"}).status_code == run
    assert client.post("/partner-check", json={}).status_code == (422 if run == 200 else run)
    assert client.get("/partner-checks").status_code == review
    assert client.get("/organization/users").status_code == members
    assert client.get("/system/users").status_code == system
    assert client.get("/api-tokens").status_code == tokens
    assert client.post("/partner-checks/delete", json={"ids": [team["own_check"].id]}).status_code == delete


def test_management_scoping_and_session_revocation(client, team, monkeypatch):
    provider_id = uuid4()
    monkeypatch.setattr("routers.members.send_registration_invite", lambda _: provider_id)
    identities = {
        "added@example.com": provider_id,
        team["review_user"].email: team["review_user"].supabase_user_id,
    }
    monkeypatch.setattr("routers.auth.authenticate_supabase_user", lambda email, _: identities[email])
    sign_in(client, team["org_admin"])

    response = client.post("/organization/users", json={"email": "added@example.com", "role": "review_user"})
    assert response.status_code == 201
    added = response.json()
    assert added["is_verified"] is False
    assert added["organization_id"] == team["org_admin"].organization_id
    assert sum(row["role"] == "review_user" for row in client.get("/organization/users").json()) == 2
    assert client.post("/organization/users", json={"email": team["outsider"].email, "role": "review_user"}).status_code == 409
    assert client.delete(f"/organization/users/{team['outsider'].id}").status_code == 404
    assert client.delete(f"/organization/users/{team['org_admin'].id}").status_code == 403
    assert client.post("/organization/users", json={"email": "illegal@example.com", "role": "super_admin"}).status_code == 422
    assert client.post("/auth/register", json={
        "email": "illegal@example.com", "role": "super_admin", "first_name": "User",
        "last_name": "Example", "organization_number": "NEW",
    }).status_code == 422

    credentials = {"email": "added@example.com", "password": "provider-fixture"}
    assert client.post("/auth/login", json=credentials).json()["permissions"] == ["review_checks"]
    old_cookie = client.cookies.get(SESSION_COOKIE_NAME)
    assert client.get("/partner-checks").status_code == 200
    sign_in(client, team["org_admin"])
    assert client.delete(f"/organization/users/{added['id']}").status_code == 204

    client.cookies.set(SESSION_COOKIE_NAME, old_cookie, domain="testserver.local", path="/")
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/login", json=credentials).status_code == 401
    sign_in(client, team["org_admin"])
    reactivated = client.post("/organization/users", json={"email": "added@example.com", "role": "request_user"})
    assert reactivated.json()["id"] == added["id"]
    client.cookies.set(SESSION_COOKIE_NAME, old_cookie, domain="testserver.local", path="/")
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/login", json=credentials).json()["permissions"] == ["run_checks"]


def test_delete_is_atomic_and_cross_organization_checks_are_hidden(client, session, team):
    sign_in(client, team["org_admin"])
    own_id, other_id = team["own_check"].id, team["other_check"].id
    assert client.get(f"/partner-checks/{other_id}").status_code == 404
    assert client.post("/partner-checks/delete", json={"ids": [own_id, other_id]}).status_code == 404
    assert client.get(f"/partner-checks/{own_id}").status_code == 200
    assert client.post("/partner-checks/delete", json={"ids": [own_id]}).status_code == 204
    assert session.get(PartnerCheck, own_id) is None
    assert client.get(f"/partner-checks/{own_id}").status_code == 404
    assert client.get("/partner-checks").json() == []


def test_combined_deletion_removes_evidence(client, session, team):
    check_id = uuid4()
    check = CombinedPartnerCheck(
        id=check_id, organization_id=team["org_admin"].organization_id, inputs={},
        completion="partial", overall_result="inconclusive",
    )
    session.add(check)
    session.flush()
    session.add(CombinedPartnerCheckSource(
        check_id=check_id, source="VIES", position=0, status="checked", details={"evidence": "fixture"},
    ))
    session.commit()
    sign_in(client, team["other_admin"])
    assert client.delete(f"/checks/{check_id}").status_code == 404
    sign_in(client, team["review_user"])
    assert client.delete(f"/checks/{check_id}").status_code == 403
    sign_in(client, team["org_admin"])
    assert client.delete(f"/checks/{check_id}").status_code == 204
    assert session.get(CombinedPartnerCheckSource, (check_id, "VIES")) is None


def test_token_lifecycle_is_org_scoped(client, session, team):
    sign_in(client, team["org_admin"])
    response = client.post("/api-tokens", json={
        "name": "Partner integration",
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
    })
    assert response.status_code == 201
    token = response.json()
    assert session.get(ApiToken, token["id"]).token_hash == sha256(token["token"].encode()).hexdigest()
    listed = client.get("/api-tokens").json()
    assert "token" not in listed[0]
    assert listed[0]["last_used_at"] == "Never"
    headers = {"Authorization": f"Bearer {token['token']}"}
    assert client.get("/test/api-token", headers=headers).status_code == 200
    sign_in(client, team["other_admin"])
    assert client.get("/api-tokens").json() == []
    assert client.post(f"/api-tokens/{token['id']}/revoke").status_code == 404
    sign_in(client, team["org_admin"])
    assert client.post(f"/api-tokens/{token['id']}/revoke").status_code == 204
    assert client.get("/test/api-token", headers=headers).status_code == 401
