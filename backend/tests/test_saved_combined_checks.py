import os
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, Table, delete, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateSchema, DropSchema
from sqlmodel import Session, create_engine, select

import database
from auth_session import SESSION_COOKIE_NAME, create_access_token
from bmf import parse_bmf_csv
from bmf_refresh import last_import_at, save_dataset
from main import app
from models import ApiToken, CombinedPartnerCheck, CombinedPartnerCheckSource, Organization, User
from partner_check_contract import PartnerSourceResult


LEGACY_REVISION = "c41e7e4ac528"
CHECKED_AT = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
VAT_NUMBER = "ATU12345678"
FINDINGS = {
    "VIES": "valid",
    "BMF": "no_match",
    "HFU": "listed",
    "Firmenbuch": "found",
    "GISA": "active",
}


def issue_token(session, organization_number, *, legacy=False):
    organization = Organization(organization_number=organization_number)
    session.add(organization)
    session.flush()
    if legacy:
        users = Table("users", MetaData(), autoload_with=session.connection())
        user_id = session.execute(users.insert().values(
            email=f"{organization_number}@example.com",
            organization_id=organization.id,
            is_verified=True,
            role="org_admin",
            created_at=datetime.now(timezone.utc),
        ).returning(users.c.id)).scalar_one()
    else:
        user = User(email=f"{organization_number}@example.com", organization_id=organization.id, is_verified=True)
        session.add(user)
        session.flush()
        user_id = user.id
    token = f"test-token-{organization_number}"
    session.add(ApiToken(
        name="Migration tests",
        token_hash=sha256(token.encode()).hexdigest(),
        organization_id=organization.id,
        created_by_user_id=user_id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
    ))
    organization_id = organization.id
    session.commit()
    return organization_id, user_id, {"Authorization": f"Bearer {token}"}


def adapter(source, finding):
    async def lookup(request):
        assert request.vat_number == VAT_NUMBER
        return PartnerSourceResult(
            source=source,
            status="checked",
            finding=finding,
            checked_at=CHECKED_AT,
            details={"example_evidence": {"records": [1, 2]}},
        )

    return lookup


def test_saved_result_preserves_inputs_and_partial_findings_for_owner(client, session, monkeypatch):
    async def failed_lookup(_):
        raise HTTPException(503)

    async def unexpected_lookup(_):
        pytest.fail("Retrieving a saved check must never rerun a source")

    adapters = {"VIES": adapter("VIES", "valid"), "BMF": failed_lookup}
    monkeypatch.setattr("routers.combined_checks.SOURCE_ADAPTERS", adapters)
    _, _, owner_headers = issue_token(session, "owner")
    _, _, other_headers = issue_token(session, "other")
    submitted = {"vat_number": " atu 12345678 ", "gisa_number": None}

    created = client.post("/checks", json=submitted, headers=owner_headers)
    assert created.status_code == 200
    result = created.json()
    assert result["completion"] == "partial"
    assert result["sources"][0]["details"] == {"example_evidence": {"records": [1, 2]}}
    assert result["sources"][1]["error"]["code"] == "provider_error"
    assert result["sources"][-1]["status"] == "missing_input"
    assert result["sources"][-1]["checked_at"] is None

    monkeypatch.setattr("routers.combined_checks.SOURCE_ADAPTERS", dict.fromkeys(FINDINGS, unexpected_lookup))
    path = f"/checks/{result['id']}"
    saved = client.get(path, headers=owner_headers)
    assert saved.status_code == 200
    assert saved.json() == {**result, "inputs": submitted, "checked_at": saved.json()["checked_at"]}
    assert datetime.fromisoformat(saved.json()["checked_at"]) >= CHECKED_AT
    assert client.get(path).status_code == 401
    assert client.get(path, headers=other_headers).status_code == 404
    assert client.get(f"/checks/{uuid4()}", headers=owner_headers).status_code == 404


@pytest.fixture
def migrated_database(monkeypatch):
    url = os.getenv("BIZ52_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set BIZ52_TEST_DATABASE_URL to run the PostgreSQL migration test")

    postgres_url = make_url(url).set(drivername="postgresql+psycopg")
    admin_engine = create_engine(postgres_url)
    schema = f"biz52_test_{uuid4().hex}"
    with admin_engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    engine = create_engine(postgres_url, connect_args={"options": f"-c search_path={schema}"})
    monkeypatch.setattr(database, "engine", engine)
    try:
        yield engine, Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    finally:
        engine.dispose()
        with admin_engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        admin_engine.dispose()


def test_postgres_upgrade_reads_legacy_and_combined_checks_and_rolls_back(migrated_database, monkeypatch):
    engine, config = migrated_database
    command.upgrade(config, LEGACY_REVISION)
    legacy_sources = [{"name": "VIES", "status": "checked", "valid": True}]
    with Session(engine) as session:
        organization_id, user_id, headers = issue_token(session, "migration-owner", legacy=True)
        legacy_checks = Table("partner_checks", MetaData(), autoload_with=session.connection())
        legacy_id = session.execute(legacy_checks.insert().values(
            organization_id=organization_id,
            initiated_by_user_id=user_id,
            identifier=VAT_NUMBER,
            checked_at=CHECKED_AT,
            sources=legacy_sources,
        ).returning(legacy_checks.c.id)).scalar_one()
        session.commit()

    command.upgrade(config, "head")
    command.upgrade(config, "head")
    imported_at = datetime.now(timezone.utc)
    records = parse_bmf_csv(
        b"Name~Firmenbuch-Nr~UID-Nr.\nExample GmbH~123456a~ATU12345678\nStand: 30.11.2026 20:25:02\n"
    )
    save_dataset(engine, records, imported_at)
    save_dataset(engine, records, imported_at - timedelta(minutes=1))
    assert last_import_at(engine) == imported_at
    monkeypatch.setattr(
        "routers.combined_checks.SOURCE_ADAPTERS",
        {source: adapter(source, finding) for source, finding in FINDINGS.items()},
    )
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE_NAME, create_access_token(user_id))
        response = client.get(f"/partner-checks/{legacy_id}")
        assert response.status_code == 200
        assert response.json()["sources"] == legacy_sources
        assert response.json()["organization_id"] == organization_id
        assert datetime.fromisoformat(response.json()["checked_at"]) == CHECKED_AT

        review_path = f"/partner-checks/{legacy_id}/review"
        assert client.put(review_path, json={"internal_reference": "PROJECT-42", "note": "Check licence"}).status_code == 200
        updated_review = client.put(review_path, json={"internal_reference": "PROJECT-43", "note": "Follow up"})
        assert updated_review.status_code == 200
        assert client.get(review_path).json() == updated_review.json()
        assert client.get(f"/partner-checks/{legacy_id}").json() == response.json()

        inputs = {
            "vat_number": VAT_NUMBER,
            "company_name": "Example GmbH",
            "firmenbuch_number": "34160k",
            "gisa_number": "24028585",
        }
        created = client.post("/checks", json=inputs, headers=headers)
        assert created.status_code == 200
        check_id = UUID(created.json()["id"])
        saved = client.get(f"/checks/{check_id}", headers=headers)
        assert saved.status_code == 200
        assert saved.json()["sources"] == created.json()["sources"]
        assert {source["source"]: source["finding"] for source in saved.json()["sources"]} == FINDINGS

        with Session(engine) as session:
            children = select(CombinedPartnerCheckSource).where(CombinedPartnerCheckSource.check_id == check_id)
            assert len(session.exec(children).all()) == 5
            session.execute(delete(CombinedPartnerCheck).where(CombinedPartnerCheck.id == check_id))
            session.commit()
            assert session.exec(children).all() == []
            session.add(CombinedPartnerCheckSource(check_id=check_id, source="VIES", position=0, status="checked"))
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
        assert client.get(f"/checks/{check_id}", headers=headers).status_code == 404
        assert client.post("/checks", json=inputs, headers=headers).status_code == 200

    command.downgrade(config, LEGACY_REVISION)
    assert not inspect(engine).has_table("combined_partner_checks")
    assert not inspect(engine).has_table("combined_partner_check_sources")
    with Session(engine) as session:
        legacy_checks = Table("partner_checks", MetaData(), autoload_with=session.connection())
        legacy = session.execute(select(legacy_checks).where(legacy_checks.c.id == legacy_id)).one()
        assert legacy.organization_id == organization_id
        assert legacy.sources == legacy_sources
    command.upgrade(config, "head")
    assert inspect(engine).has_table("combined_partner_check_sources")
