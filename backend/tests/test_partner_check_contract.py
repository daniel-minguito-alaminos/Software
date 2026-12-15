import pytest
from pydantic import ValidationError

from partner_check_contract import MultiSourceCheckResult, PartnerCheckInput, PartnerSourceResult


def test_vat_only_request_is_valid():
    request = PartnerCheckInput(vat_number=" atU 12345678 ")

    assert request.vat_number == "ATU12345678"
    assert request.firmenbuch_number is None


def test_register_numbers_preserve_leading_zeros():
    request = PartnerCheckInput(firmenbuch_number=" 001234A ", gisa_number=" 00123456 ")

    assert request.firmenbuch_number == "001234a"
    assert request.gisa_number == "00123456"


def test_gisa_only_request_is_valid():
    assert PartnerCheckInput(gisa_number="00123456").gisa_number == "00123456"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"vat_number": "AT!"},
        {"vat_number": "ATU12345678", "firmenbuch_number": "1234567a"},
        {"company_name": "Example GmbH", "gisa_number": "12X"},
        {"company_name": "  "},
    ],
)
def test_invalid_partner_check_requests_are_rejected(payload):
    with pytest.raises(ValidationError):
        PartnerCheckInput.model_validate(payload)


def test_unavailable_source_cannot_have_a_business_finding():
    with pytest.raises(ValidationError):
        PartnerSourceResult(
            source="VIES", status="unavailable", finding="invalid", checked_at=None,
            error={"code": "timeout", "message": "VIES timed out."},
        )


def test_openapi_publishes_valid_examples_and_preserves_existing_routes(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert "/checks/vat" in spec["paths"]
    assert "/partner-check" in spec["paths"]
    assert "PartnerCheckInput" in spec["components"]["schemas"]
    assert "MultiSourceCheckResult" in spec["components"]["schemas"]

    examples = spec["components"]["examples"]
    for key in ("partnerCheckRequest", "partnerCheckVatOnlyRequest"):
        PartnerCheckInput.model_validate(examples[key]["value"])

    for key in ("complete", "adverseFinding", "missingInput", "sourceUnavailable"):
        MultiSourceCheckResult.model_validate(examples[key]["value"])
        assert examples[key]["summary"] in spec["info"]["description"]

    unavailable = examples["sourceUnavailable"]["value"]
    assert unavailable["completion"] == "partial"
    assert unavailable["sources"][0]["finding"] is None
    unavailable["overall_result"] = "no_findings"
    with pytest.raises(ValidationError):
        MultiSourceCheckResult.model_validate(unavailable)


def test_existing_vat_route_returns_legacy_shape(client, monkeypatch):
    from types import SimpleNamespace

    from auth_session import get_current_user
    from main import app

    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        organization_id=1, role="request_user",
    )
    async def check_vat_number(vat_number):
        assert vat_number == "ATU12345678"
        return False

    monkeypatch.setattr("main.check_vat_number", check_vat_number)
    response = client.post("/checks/vat", json={"vat_number": "atu 12345678"})

    assert response.status_code == 200
    assert response.json() == {"vat_number": "ATU12345678", "valid": False}
