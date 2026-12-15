import asyncio
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import UUID
from xml.etree import ElementTree as ET

import httpx
import pytest
from fastapi import HTTPException

from bmf_refresh import refresh_dataset
from models import ApiToken, Organization, User
from partner_check_contract import PartnerCheckInput, PartnerSourceResult
from partner_check_service import get_source_timeouts, run_combined_check


FULL_REQUEST = {
    "vat_number": "ATU12345678",
    "firmenbuch_number": "123456a",
    "company_name": "Example GmbH",
    "gisa_number": "00123456",
}
FINDINGS = {"VIES": "valid", "BMF": "no_match", "HFU": "listed", "Firmenbuch": "found", "GISA": "active"}


def adapter(source, finding, details=None):
    async def lookup(_):
        return PartnerSourceResult(
            source=source,
            status="checked",
            finding=finding,
            checked_at=datetime.now(timezone.utc),
            details=details,
        )

    return lookup


@pytest.fixture
def adapters():
    return {source: adapter(source, finding) for source, finding in FINDINGS.items()}


def run(adapters, request=None, **timeout_overrides):
    timeouts = dict.fromkeys(FINDINGS, 1.0)
    timeouts.update(timeout_overrides)
    inputs = PartnerCheckInput.model_validate(FULL_REQUEST if request is None else request)
    return asyncio.run(run_combined_check(inputs, adapters, timeouts))


def test_all_sources_can_complete_and_ids_are_unique(adapters):
    result = run(adapters)

    assert result.id != run(adapters).id
    assert result.completion == "complete"
    assert result.overall_result == "no_findings"
    assert [entry.source for entry in result.sources] == list(FINDINGS)
    assert {entry.source: entry.finding for entry in result.sources} == FINDINGS


def test_adverse_finding_is_distinct_from_completion(adapters):
    adapters["VIES"] = adapter("VIES", "invalid")

    result = run(adapters)

    assert result.completion == "complete"
    assert result.overall_result == "review_required"
    assert result.sources[0].status == "checked"
    assert result.sources[0].finding == "invalid"


def test_timeout_preserves_other_findings(adapters):
    async def never_responds(_):
        await asyncio.Event().wait()

    adapters["GISA"] = never_responds
    adapters["BMF"] = adapter("BMF", "confirmed_match")

    result = run(adapters, GISA=0.01)

    assert result.completion == "partial"
    assert result.overall_result == "review_required"
    assert len(result.sources) == 5
    assert result.sources[-1].error.code == "timeout"
    assert result.sources[-1].finding is None
    assert result.sources[0].finding == "valid"
    assert result.sources[1].finding == "confirmed_match"


def test_multiple_provider_and_adapter_failures_are_isolated(adapters):
    async def provider_error(_):
        raise HTTPException(503, "external provider is down")

    async def adapter_error(_):
        raise RuntimeError("unexpected response")

    adapters["HFU"] = provider_error
    adapters["Firmenbuch"] = adapter_error
    adapters["GISA"] = adapter("VIES", "valid")

    result = run(adapters)

    assert result.completion == "partial"
    assert result.overall_result == "inconclusive"
    assert [entry.error.code if entry.error else None for entry in result.sources] == [
        None, None, "provider_error", "adapter_error", "adapter_error",
    ]
    assert result.sources[1].finding == "no_match"


def test_ineligible_source_is_skipped(adapters):
    async def must_not_run(_):
        pytest.fail("GISA lookup received incomplete input")

    adapters["GISA"] = must_not_run
    request = {"vat_number": FULL_REQUEST["vat_number"]}

    result = run(adapters, request)

    assert result.completion == "partial"
    assert result.overall_result == "inconclusive"
    assert result.sources[-1].status == "missing_input"
    assert result.sources[-1].details == {"any_of_fields": ["gisa_number", "firmenbuch_number"]}
    assert all(entry.status == "checked" for entry in result.sources[:3])


def test_mismatched_identity_is_visible_and_excluded_from_findings(adapters):
    adapters["Firmenbuch"] = adapter(
        "Firmenbuch", "found", {"matched_identifiers": {"firmenbuch_number": "999999b"}},
    )

    result = run(adapters)

    assert result.completion == "partial"
    assert result.overall_result == "review_required"
    assert result.sources[3].error.code == "identity_mismatch"
    assert result.sources[3].details == {"conflicting_fields": ["firmenbuch_number"]}
    assert result.sources[3].finding is None


def test_timeout_is_configurable_by_source(monkeypatch):
    monkeypatch.setenv("CHECK_GISA_TIMEOUT_SECONDS", "1.5")
    monkeypatch.setenv("CHECK_VIES_TIMEOUT_SECONDS", "3")

    timeouts = get_source_timeouts()

    assert timeouts["GISA"] == 1.5
    assert timeouts["VIES"] == 3


@pytest.fixture
def token_headers(session):
    org = Organization(organization_number="BIZ51-TEST-ORG")
    session.add(org)
    session.flush()
    user = User(email="biz51@example.com", organization_id=org.id, is_verified=True)
    session.add(user)
    session.flush()
    token = "biz51-local-test-token"
    session.add(ApiToken(
        organization_id=org.id,
        created_by_user_id=user.id,
        name="BIZ-51 tests",
        token_hash=sha256(token.encode()).hexdigest(),
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
    ))
    session.commit()
    return {"Authorization": f"Bearer {token}"}


def test_post_checks_requires_an_api_token(client):
    assert client.post("/checks", json=FULL_REQUEST).status_code == 401


def test_invalid_input_returns_422_before_any_lookup(client, token_headers, monkeypatch):
    async def must_not_run(_):
        pytest.fail("Malformed input reached an adapter")

    monkeypatch.setattr("routers.combined_checks.SOURCE_ADAPTERS", dict.fromkeys(FINDINGS, must_not_run))
    response = client.post("/checks", json={**FULL_REQUEST, "vat_number": "ATU123"}, headers=token_headers)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "vat_number"]


@pytest.mark.parametrize("configure_gisa", [False, True])
def test_authenticated_route_checks_configured_sources_and_saves_findings(
    client, session, token_headers, monkeypatch, configure_gisa, firmenbuch_extract,
):
    async def vies(vat_number):
        assert vat_number == FULL_REQUEST["vat_number"]
        return True

    async def bmf_csv():
        return (
            "Name~Firmenbuch-Nr~UID-Nr.\n"
            "Example GmbH~123456a~ATU12345678\n"
            "Stand: 30.11.2026 20:25:02\n"
        ).encode()

    async def hfu_response(_payload, **_kwargs):
        return b"""<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
          <soap:Body><h:dienstgeberAbfragenResponse xmlns:h="http://AGHExternWS_3_0.extern_3_0.ws.agh.noegkk.sozvers.at/">
            <auftragnehmerRS><uid>ATU12345678</uid><hfuListeDgJN>J</hfuListeDgJN>
            <hfuListeEpuJN>N</hfuListeEpuJN></auftragnehmerRS>
          </h:dienstgeberAbfragenResponse></soap:Body></soap:Envelope>"""

    async def fb_response(number, _reference_date, _api_key):
        assert number == FULL_REQUEST["firmenbuch_number"]
        return httpx.Response(200, text=firmenbuch_extract.replace("034160 k", "123456 a"))

    async def gisa_response(_client, _key, operation, fields):
        assert operation == "GetGewerbeV2"
        assert fields == {"GISAZahl": FULL_REQUEST["gisa_number"]}
        return ET.fromstring("""<GetGewerbeV2Result><Gewerbe>
          <GISAZahl>123456</GISAZahl><InhaberDaten><Inhaber><JurPerson>
          <Firmenname>Example GmbH</Firmenname><FBNummer>123456a</FBNummer>
          </JurPerson></Inhaber></InhaberDaten>
        </Gewerbe></GetGewerbeV2Result>""")

    monkeypatch.setattr("partner_check_service.check_vat_number", vies)
    monkeypatch.setattr("bmf.fetch_bmf_csv", bmf_csv)
    assert asyncio.run(refresh_dataset(session.get_bind()))
    monkeypatch.setenv("HFU_CALLER_UID", "ATU12345677")
    monkeypatch.setattr("hfu.fetch_hfu_response", hfu_response)
    monkeypatch.setenv("FIRMENBUCH_API_KEY", "local-test-key")
    monkeypatch.setattr("firmenbuch._fetch_extract", fb_response)
    if configure_gisa:
        monkeypatch.setenv("GISA_API_KEY", "example-test-key")
        monkeypatch.setattr("gisa.httpx.AsyncClient", lambda **_: nullcontext())
        monkeypatch.setattr("gisa._call_gisa", gisa_response)
    else:
        monkeypatch.delenv("GISA_API_KEY", raising=False)
    response = client.post("/checks", json=FULL_REQUEST, headers=token_headers)

    assert response.status_code == 200
    result = response.json()
    UUID(result["id"])
    assert result["completion"] == ("complete" if configure_gisa else "partial")
    assert result["overall_result"] == "review_required"
    assert result["sources"][0]["finding"] == "valid"
    bmf = result["sources"][1]
    assert bmf["finding"] == "confirmed_match"
    assert bmf["details"]["dataset_imported_at"]
    assert bmf["details"]["dataset_stale"] is False
    assert result["sources"][2]["finding"] == "listed"
    firmenbuch = result["sources"][3]
    assert firmenbuch["finding"] == "found"
    assert firmenbuch["details"]["company"]["company_name"] == "Example Construction GmbH"
    gisa = result["sources"][4]
    if configure_gisa:
        assert gisa["finding"] == "unknown"
        assert gisa["details"]["licences"][0]["company_name"] == "Example GmbH"
    else:
        assert gisa["error"]["code"] == "api_key_not_configured"
    saved = client.get(f"/checks/{result['id']}", headers=token_headers)
    assert saved.status_code == 200
    assert saved.json()["sources"][3:] == [firmenbuch, gisa]


def test_openapi_documents_request_examples_and_bearer_authentication(client):
    operation = client.get("/openapi.json").json()["paths"]["/checks"]["post"]

    assert {"HTTPBearer": []} in operation["security"]
    assert "partnerCheckVatOnlyRequest" in operation["requestBody"]["content"]["application/json"]["examples"]
    assert "sourceUnavailable" in operation["responses"]["200"]["content"]["application/json"]["examples"]
