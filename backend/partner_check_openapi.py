import json

from pydantic.json_schema import models_json_schema

from partner_check_contract import MultiSourceCheckResult, PartnerCheckInput, PartnerSourceResult


REQUEST_EXAMPLE = PartnerCheckInput(
    vat_number="ATU12345678",
    firmenbuch_number="012345a",
    company_name="Example Construction GmbH",
    gisa_number="00123456",
).model_dump(mode="json", exclude_none=True)
LOOKUP_TIME = "2026-11-30T12:00:00Z"
CHECKED_SOURCES = [
    PartnerSourceResult(source="VIES", status="checked", finding="valid", checked_at=LOOKUP_TIME),
    PartnerSourceResult(source="BMF", status="checked", finding="no_match", checked_at=LOOKUP_TIME),
    PartnerSourceResult(source="HFU", status="checked", finding="listed", checked_at=LOOKUP_TIME),
    PartnerSourceResult(source="Firmenbuch", status="checked", finding="found", checked_at=LOOKUP_TIME),
    PartnerSourceResult(source="GISA", status="checked", finding="active", checked_at=LOOKUP_TIME),
]

RESPONSE_EXAMPLES = {
    "complete": MultiSourceCheckResult(
        id="de8da98d-d8ff-46d3-a3be-9ac915b36101",
        completion="complete",
        overall_result="no_findings",
        sources=CHECKED_SOURCES,
    ),
    "adverseFinding": MultiSourceCheckResult(
        id="de8da98d-d8ff-46d3-a3be-9ac915b36102",
        completion="complete",
        overall_result="review_required",
        sources=[
            PartnerSourceResult(source="VIES", status="checked", finding="invalid", checked_at=LOOKUP_TIME),
            *CHECKED_SOURCES[1:],
        ],
    ),
    "missingInput": MultiSourceCheckResult(
        id="de8da98d-d8ff-46d3-a3be-9ac915b36103",
        completion="partial",
        overall_result="inconclusive",
        sources=[
            *CHECKED_SOURCES[:3],
            PartnerSourceResult(
                source="Firmenbuch",
                status="missing_input",
                finding=None,
                checked_at=None,
                error={"code": "missing_input", "message": "Supply a Firmenbuch number."},
            ),
            PartnerSourceResult(
                source="GISA",
                status="missing_input",
                finding=None,
                checked_at=None,
                error={"code": "missing_input", "message": "Supply a GISA licence number or Firmenbuch number."},
            ),
        ],
    ),
    "sourceUnavailable": MultiSourceCheckResult(
        id="de8da98d-d8ff-46d3-a3be-9ac915b36104",
        completion="partial",
        overall_result="inconclusive",
        sources=[
            PartnerSourceResult(
                source="VIES",
                status="unavailable",
                finding=None,
                checked_at=LOOKUP_TIME,
                error={"code": "timeout", "message": "VIES did not respond in time."},
            ),
            *CHECKED_SOURCES[1:],
        ],
    ),
}

EXAMPLE_LABELS = {
    "complete": "Complete check with no findings",
    "adverseFinding": "VIES reports an invalid UID",
    "missingInput": "GISA and Firmenbuch lookup identifiers are missing",
    "sourceUnavailable": "VIES is unavailable and the other results are retained",
}
REQUEST_EXAMPLES = {
    "partnerCheckRequest": {"summary": "Request with all identifiers", "value": REQUEST_EXAMPLE},
    "partnerCheckVatOnlyRequest": {
        "summary": "Request with only a VAT number",
        "value": {"vat_number": REQUEST_EXAMPLE["vat_number"]},
    },
    "partnerCheckGisaCompanyRequest": {
        "summary": "GISA V2 search by Firmenbuch number",
        "value": {"firmenbuch_number": "34160k"},
    },
}
OPENAPI_RESPONSE_EXAMPLES = {
    key: {"summary": EXAMPLE_LABELS[key], "value": result.model_dump(mode="json")}
    for key, result in RESPONSE_EXAMPLES.items()
}


def add_partner_check_contract(schema: dict) -> dict:
    """Publish the shared models and examples in the API overview."""
    components = schema.setdefault("components", {})
    published_examples = components.setdefault("examples", {})
    if "partnerCheckRequest" in published_examples:
        return schema

    _, definitions = models_json_schema(
        [(PartnerCheckInput, "validation"), (MultiSourceCheckResult, "serialization")],
        ref_template="#/components/schemas/{model}",
    )
    schemas = components.setdefault("schemas", {})
    for name, definition in definitions["$defs"].items():
        schemas.setdefault(name, definition)

    examples = {**REQUEST_EXAMPLES, **OPENAPI_RESPONSE_EXAMPLES}
    published_examples.update(examples)

    description = [
        "## Combined partner check contract (BIZ-45)",
        "`POST /checks` runs and saves the combined check with an organisation API token. "
        "`GET /checks/{check_id}` returns the saved result for the same organisation. "
        "The examples below use sample data. `POST /checks/vat` is the VAT-only endpoint.",
        "| Source | Input used for lookup |\n| --- | --- |\n"
        "| VIES | `vat_number` with a country prefix |\n"
        "| BMF | Austrian VAT number or Firmenbuch number for an exact match, or `company_name` for a possible match |\n"
        "| HFU | `vat_number` as the partner's Austrian UID. The service also requires the caller's identifier. |\n"
        "| Firmenbuch | `firmenbuch_number` |\n"
        "| GISA V2 | `gisa_number` for one licence or `firmenbuch_number` for the company's licences |",
        "Submit the fields you have. Malformed supplied fields are validation errors. "
        "When an otherwise valid request lacks input for one source, that source reports `missing_input`.",
        "`checked` means the source returned a finding. `unavailable` means it could not be checked. "
        "A check is `partial` when any source could not be checked. A finding requiring attention is "
        "reported as `review_required` even in a partial check. Other partial checks are `inconclusive`.",
    ]
    for example in examples.values():
        value = json.dumps(example["value"], indent=2)
        description.append(f"### {example['summary']}\n\n```json\n{value}\n```")
    info = schema["info"]
    info["description"] = "\n\n".join(filter(None, [info.get("description"), *description]))
    return schema
