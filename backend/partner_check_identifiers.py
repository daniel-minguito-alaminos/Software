from typing import Literal

from pydantic import BaseModel, Field

from partner_check_contract import (
    PartnerCheckInput,
    PartnerIdentifiers,
    PartnerSourceError,
    PartnerSourceResult,
    SourceName,
)


StableIdentifier = Literal["vat_number", "firmenbuch_number", "gisa_number"]
STABLE_IDENTIFIERS: tuple[StableIdentifier, ...] = ("vat_number", "firmenbuch_number", "gisa_number")
SOURCE_FIELDS: dict[SourceName, tuple[str, ...]] = {
    "VIES": ("vat_number",),
    "BMF": ("vat_number", "firmenbuch_number", "company_name"),
    "HFU": ("vat_number",),
    "Firmenbuch": ("firmenbuch_number",),
    "GISA": ("gisa_number", "firmenbuch_number"),
}


def missing_source_inputs(request: PartnerCheckInput) -> dict[SourceName, PartnerSourceResult]:
    """Provide missing-input results for only the sources that cannot run."""
    results: dict[SourceName, PartnerSourceResult] = {}
    for source, fields in SOURCE_FIELDS.items():
        missing = [field for field in fields if getattr(request, field) is None]
        if source == "BMF":
            if request.firmenbuch_number or request.company_name or (request.vat_number or "").startswith("ATU"):
                continue
            message = "Supply an Austrian VAT number, Firmenbuch number, or company name for BMF."
            details = {"any_of_fields": list(fields)}
        elif source == "HFU" and (request.vat_number is None or not request.vat_number.startswith("ATU")):
            missing = ["vat_number"]
            message = "Supply an Austrian VAT number for the HFU lookup."
            details = {"missing_fields": missing}
        elif source == "GISA":
            if request.gisa_number or request.firmenbuch_number:
                continue
            message = "Supply a GISA licence number or Firmenbuch number for GISA."
            details = {"any_of_fields": list(fields)}
        elif missing:
            message = "Supply the following fields: " + ", ".join(missing) + "."
            details = {"missing_fields": missing}
        else:
            continue
        results[source] = PartnerSourceResult(
            source=source,
            status="missing_input",
            finding=None,
            checked_at=None,
            error=PartnerSourceError(code="missing_input", message=message),
            details=details,
        )
    return results


class IdentityResolution(BaseModel):
    status: Literal["verified", "identity_mismatch", "ambiguous_identity", "unverified_identity"]
    conflicting_fields: list[StableIdentifier] = Field(default_factory=list)
    reusable_identifiers: dict[StableIdentifier, str] = Field(default_factory=dict)


def resolve_source_identity(requested: PartnerIdentifiers, returned: PartnerIdentifiers) -> IdentityResolution:
    """Compare one source record with the requested partner before reusing its identifiers."""
    conflicting_fields: list[StableIdentifier] = []
    reusable_identifiers: dict[StableIdentifier, str] = {}
    shared_identifier_matches = False

    for field in STABLE_IDENTIFIERS:
        received = getattr(returned, field)
        if received is None:
            continue
        reusable_identifiers[field] = received

        expected = getattr(requested, field)
        if expected is None:
            continue
        if field == "firmenbuch_number":
            # Registry numbers may omit leading zeros. Keep the original value for reporting.
            expected = expected.zfill(7)
            received = received.zfill(7)
        if expected == received:
            shared_identifier_matches = True
        else:
            conflicting_fields.append(field)

    if conflicting_fields:
        return IdentityResolution(status="identity_mismatch", conflicting_fields=conflicting_fields)
    if shared_identifier_matches:
        return IdentityResolution(status="verified", reusable_identifiers=reusable_identifiers)
    if requested.company_name and returned.company_name:
        return IdentityResolution(status="ambiguous_identity")
    return IdentityResolution(status="unverified_identity")
