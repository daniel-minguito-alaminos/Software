from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from auth_session import get_current_user
from main import app
from partner_check_contract import PartnerCheckInput, PartnerIdentifiers
from partner_check_identifiers import missing_source_inputs, resolve_source_identity


def test_normalisation_preserves_significant_characters_and_leading_zeros():
    request = PartnerCheckInput(
        vat_number=" atU 01234567 ",
        firmenbuch_number=" 001234A ",
        company_name="  A & B  GmbH ",
        gisa_number=" 00123456 ",
    )

    assert request.model_dump() == {
        "vat_number": "ATU01234567",
        "firmenbuch_number": "001234a",
        "company_name": "A & B  GmbH",
        "gisa_number": "00123456",
    }
    assert missing_source_inputs(request) == {}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("vat_number", "ATU12345"),
        ("vat_number", "ATU1234567O"),
        ("vat_number", "DE12ß"),
        ("firmenbuch_number", "001234"),
        ("firmenbuch_number", "001234K"),
        ("gisa_number", "001-234"),
        ("company_name", "   "),
    ],
)
def test_malformed_identifiers_report_the_affected_field(field, value):
    with pytest.raises(ValidationError) as error:
        PartnerCheckInput.model_validate({field: value})

    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize(
    ("path", "field", "vat_number", "adapter"),
    [
        ("/checks/vat", "vat_number", "ATU?", "main.check_vat_number"),
        ("/partner-check", "identifier", "ATU12345", "routers.partner_checks.check_vat_number"),
    ],
)
def test_existing_vat_routes_reject_bad_input_before_lookup(client, monkeypatch, path, field, vat_number, adapter):
    async def unexpected_lookup(_):
        pytest.fail("An invalid VAT number must never reach VIES")

    monkeypatch.setattr(adapter, unexpected_lookup)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(organization_id=1, role="request_user")

    response = client.post(path, json={field: vat_number})

    assert response.status_code == 422


def test_only_source_without_required_input_is_skipped():
    request = PartnerCheckInput(vat_number="ATU12345678", company_name="Example GmbH")

    results = missing_source_inputs(request)

    assert set(results) == {"GISA", "Firmenbuch"}
    assert results["GISA"].status == "missing_input"
    assert results["GISA"].checked_at is None
    assert results["GISA"].details == {"any_of_fields": ["gisa_number", "firmenbuch_number"]}


def test_non_austrian_vat_can_run_in_vies_but_not_hfu():
    results = missing_source_inputs(PartnerCheckInput(vat_number="DE123456789"))

    assert set(results) == {"BMF", "HFU", "Firmenbuch", "GISA"}
    assert results["HFU"].details == {"missing_fields": ["vat_number"]}
    assert "Austrian" in results["HFU"].error.message


def test_verified_identity_can_provide_additional_identifiers():
    requested = PartnerIdentifiers(firmenbuch_number="1234a")
    returned = PartnerIdentifiers(firmenbuch_number="001234a", vat_number="ATU01234567")

    result = resolve_source_identity(requested, returned)

    assert result.status == "verified"
    assert result.reusable_identifiers == {"firmenbuch_number": "001234a", "vat_number": "ATU01234567"}


def test_shared_vat_does_not_override_a_conflicting_firmenbuch_number():
    requested = PartnerIdentifiers(vat_number="ATU12345678", firmenbuch_number="123456a")
    returned = PartnerIdentifiers(vat_number="ATU12345678", firmenbuch_number="999999b", gisa_number="123456")

    result = resolve_source_identity(requested, returned)

    assert result.status == "identity_mismatch"
    assert result.conflicting_fields == ["firmenbuch_number"]
    assert result.reusable_identifiers == {}


def test_name_alone_does_not_verify_an_identity():
    requested = PartnerIdentifiers(company_name="Example GmbH")
    returned = PartnerIdentifiers(company_name="Example GmbH", vat_number="ATU12345678")

    result = resolve_source_identity(requested, returned)

    assert result.status == "ambiguous_identity"
    assert result.reusable_identifiers == {}


def test_non_overlapping_identifiers_are_not_reused():
    result = resolve_source_identity(
        PartnerIdentifiers(vat_number="ATU12345678"), PartnerIdentifiers(firmenbuch_number="123456a"),
    )

    assert result.status == "unverified_identity"
    assert result.reusable_identifiers == {}
