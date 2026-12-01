import re
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    field_validator,
    model_validator,
)


SourceName = Literal["VIES", "BMF", "HFU", "Firmenbuch", "GISA"]
SourceStatus = Literal["checked", "missing_input", "unavailable"]
CheckCompletion = Literal["complete", "partial"]
CheckOutcome = Literal["review_required", "inconclusive", "no_findings"]
VAT_NUMBER_PATTERN = r"^[A-Z]{2}[A-Z0-9]{2,12}$"
AUSTRIAN_VAT_NUMBER_PATTERN = r"^ATU[0-9]{8}$"

# Keep findings specific to the source even though the envelope is shared.
SOURCE_FINDINGS: dict[SourceName, set[str]] = {
    "VIES": {"valid", "invalid"},
    "BMF": {"confirmed_match", "possible_match", "no_match"},
    "HFU": {"listed", "not_listed"},
    "Firmenbuch": {"found", "no_record", "ambiguous_match"},
    "GISA": {"active", "inactive", "no_record", "ambiguous_match", "unknown"},
}
REVIEW_FINDINGS = {
    "invalid", "confirmed_match", "possible_match", "not_listed", "no_record",
    "ambiguous_match", "inactive", "unknown",
}
IDENTITY_REVIEW_ERRORS = {"identity_mismatch", "ambiguous_identity"}


def normalize_vat_number(value: str) -> str:
    return "".join(value.split()).upper()


class PartnerIdentifiers(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vat_number: str | None = Field(
        default=None,
        pattern=VAT_NUMBER_PATTERN,
        description="Country-prefixed VAT/UID for VIES. HFU can use the partner's Austrian UID.",
    )
    firmenbuch_number: str | None = Field(
        default=None,
        pattern=r"^[0-9]{1,6}[a-z]$",
        description="Firmenbuch number with up to six digits and a letter. Leading zeros are preserved.",
    )
    company_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] | None = Field(
        default=None,
        description="Company name for BMF candidate matching.",
    )
    gisa_number: str | None = Field(
        default=None,
        pattern=r"^[0-9]{1,10}$",
        description="GISA V2 licence number as a string. It takes precedence over a company-wide GISA search.",
    )

    @field_validator("vat_number", mode="before")
    @classmethod
    def normalize_vat(cls, value: object) -> object:
        if isinstance(value, str):
            if any(not char.isascii() and not char.isspace() for char in value):
                raise ValueError("Use ASCII letters and digits in a VAT number.")
            return normalize_vat_number(value)
        return value

    @field_validator("vat_number")
    @classmethod
    def validate_austrian_vat(cls, value: str | None) -> str | None:
        if value and value.startswith("AT") and not re.fullmatch(AUSTRIAN_VAT_NUMBER_PATTERN, value):
            raise ValueError("An Austrian VAT number must be ATU followed by eight digits.")
        return value

    @field_validator("firmenbuch_number", "gisa_number", mode="before")
    @classmethod
    def normalize_register_number(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            if not value.isascii():
                raise ValueError("Use ASCII letters and digits in a registry number.")
            return value.lower()
        return value


class PartnerCheckInput(PartnerIdentifiers):
    @model_validator(mode="after")
    def require_usable_input(self) -> Self:
        if all(value is None for value in (self.vat_number, self.firmenbuch_number, self.company_name, self.gisa_number)):
            raise ValueError("Supply a VAT number, Firmenbuch number, company name, or GISA licence number.")
        return self


class PartnerSourceError(BaseModel):
    code: str = Field(min_length=1, description="Machine-readable reason, such as timeout or missing_input.")
    message: str = Field(min_length=1, description="Explanation for the API client.")


class PartnerSourceResult(BaseModel):
    source: SourceName
    status: SourceStatus
    finding: str | None = Field(description="Source-specific business finding, populated when checked.")
    checked_at: AwareDatetime | None = Field(description="Lookup timestamp, or null when no lookup ran.")
    error: PartnerSourceError | None = None
    details: dict[str, JsonValue] | None = Field(default=None, description="Optional source-specific details.")

    @model_validator(mode="after")
    def validate_execution_result(self) -> Self:
        if self.status == "checked":
            if self.finding not in SOURCE_FINDINGS[self.source] or self.checked_at is None or self.error is not None:
                raise ValueError("A checked source requires a finding and timestamp, with no error.")
        elif self.finding is not None or self.error is None:
            raise ValueError("A source that could not be checked requires an error and a null finding.")
        if self.status == "missing_input" and self.checked_at is not None:
            raise ValueError("A source with missing input must have a null lookup timestamp.")
        return self


def summarize_source_results(sources: list[PartnerSourceResult]) -> tuple[CheckCompletion, CheckOutcome]:
    completion: CheckCompletion = (
        "complete" if all(result.status == "checked" for result in sources) else "partial"
    )
    if any(
        result.finding in REVIEW_FINDINGS or (result.error and result.error.code in IDENTITY_REVIEW_ERRORS)
        for result in sources
    ):
        return completion, "review_required"
    return completion, "no_findings" if completion == "complete" else "inconclusive"


class CombinedCheckSummary(BaseModel):
    id: UUID = Field(description="Unique identifier of the combined partner check.")
    completion: CheckCompletion
    overall_result: CheckOutcome


class SavedMultiSourceCheckResult(CombinedCheckSummary):
    inputs: dict[str, str | None] = Field(description="Identifiers as submitted with the original request.")
    checked_at: AwareDatetime = Field(description="When the combined check completed.")
    sources: list[PartnerSourceResult]


class MultiSourceCheckResult(CombinedCheckSummary):
    sources: list[PartnerSourceResult] = Field(min_length=5, max_length=5)

    @model_validator(mode="after")
    def validate_summary(self) -> Self:
        if {result.source for result in self.sources} != SOURCE_FINDINGS.keys():
            raise ValueError("Include exactly one result for each supported source.")

        completion, outcome = summarize_source_results(self.sources)
        if self.completion != completion:
            raise ValueError("Completion must reflect which sources were checked.")
        if self.overall_result != outcome:
            raise ValueError("The overall result must reflect the findings and completion.")
        return self
