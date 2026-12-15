import csv
import io
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

import httpx
from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, ValidationError

from models import BmfDataset

from partner_check_contract import (
    AUSTRIAN_VAT_NUMBER_PATTERN,
    PartnerCheckInput,
    PartnerIdentifiers,
    PartnerSourceError,
    PartnerSourceResult,
    normalize_vat_number,
)
from partner_check_identifiers import resolve_source_identity


BMF_CSV_URL = "https://service.bmf.gv.at/service/allg/lsu/__Gen_Csv.asp"
REQUIRED_COLUMNS = {"Name", "Firmenbuch-Nr", "UID-Nr."}
MATCH_FIELDS = ("vat_number", "firmenbuch_number")
BMF_DATASET_ID = 1
BMF_FRESHNESS = timedelta(hours=24)


def bmf_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class BmfRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    identifiers: PartnerIdentifiers
    publication_date: str | None

    def evidence(self, basis: str) -> dict[str, JsonValue]:
        return {
            **self.identifiers.model_dump(mode="json", exclude_none=True),
            "publication_date": self.publication_date,
            "match_basis": basis,
        }


BMF_RECORDS = TypeAdapter(list[BmfRecord])


def parse_bmf_csv(content: bytes) -> list[BmfRecord]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252")

    rows = csv.reader(io.StringIO(text, newline=""), delimiter="~", strict=True)
    header = [column.strip() for column in next(rows, [])]
    if not REQUIRED_COLUMNS.issubset(header) or len(set(header)) != len(header):
        raise ValueError("The BMF CSV header does not match the official export.")

    records: list[BmfRecord] = []
    has_footer = False
    for row in rows:
        if not any(value.strip() for value in row):
            continue
        if has_footer:
            raise ValueError("The BMF CSV contains data after the final timestamp.")
        if len(row) == 1 and re.fullmatch(r"Stand:\s*\d{2}\.\d{2}\.\d{4}\s+\d{2}:\d{2}:\d{2}", row[0].strip()):
            has_footer = True
            continue
        if len(row) != len(header):
            raise ValueError("The BMF CSV contains a malformed row.")

        fields = dict(zip(header, (value.strip() for value in row), strict=True))
        if not fields["Name"]:
            raise ValueError("A BMF record is missing its name.")
        vat_number = normalize_vat_number(fields["UID-Nr."])
        firmenbuch_number = fields["Firmenbuch-Nr"].lower()
        records.append(BmfRecord(
            identifiers=PartnerIdentifiers(
                company_name=fields["Name"],
                vat_number=vat_number if re.fullmatch(AUSTRIAN_VAT_NUMBER_PATTERN, vat_number) else None,
                firmenbuch_number=(
                    firmenbuch_number if re.fullmatch(r"[0-9]{1,6}[a-z]", firmenbuch_number) else None
                ),
            ),
            publication_date=fields.get("Veröffentlichung") or None,
        ))

    if not records or not has_footer:
        raise ValueError("The BMF CSV did not contain usable records.")
    return records


def normalize_name(name: str) -> str:
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", name).casefold())
    return re.sub(r"\s+(?:gmbh(?: co (?:kg|og))?|ag|og|kg|flexco|e u)$", "", " ".join(words))


def names_are_similar(requested: str, returned: str) -> bool:
    if not requested or not returned:
        return False
    if requested == returned:
        return True
    return min(len(requested), len(returned)) >= 8 and SequenceMatcher(None, requested, returned).ratio() >= 0.9


async def fetch_bmf_csv() -> bytes:
    async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as client:
        response = await client.get(BMF_CSV_URL)
        response.raise_for_status()
        return response.content


def unavailable(code: str, message: str, checked_at: datetime) -> PartnerSourceResult:
    return PartnerSourceResult(
        source="BMF",
        status="unavailable",
        finding=None,
        checked_at=checked_at,
        error=PartnerSourceError(code=code, message=message),
        details={"source_url": BMF_CSV_URL},
    )


async def check_bmf(request: PartnerCheckInput, snapshot: BmfDataset | None = None) -> PartnerSourceResult:
    checked_at = datetime.now(timezone.utc)
    if snapshot is None:
        return unavailable("dataset_missing", "No validated BMF dataset has been imported yet.", checked_at)

    try:
        records = BMF_RECORDS.validate_python(snapshot.records)
    except ValidationError:
        return unavailable("invalid_dataset", "The stored BMF dataset is not usable.", checked_at)
    if not records:
        return unavailable("invalid_dataset", "The stored BMF dataset contains no usable records.", checked_at)

    imported_at = bmf_utc(snapshot.imported_at)
    details: dict[str, JsonValue] = {
        "source_url": BMF_CSV_URL,
        "dataset_imported_at": imported_at.isoformat(),
        "dataset_retrieved_at": imported_at.isoformat(),
        "dataset_stale": checked_at - imported_at > BMF_FRESHNESS,
    }
    confirmed: list[JsonValue] = []
    possible: list[JsonValue] = []
    requested_name = normalize_name(request.company_name or "")
    for record in records:
        identity = resolve_source_identity(request, record.identifiers)
        shared = {
            field: value
            for field in MATCH_FIELDS
            if (value := getattr(record.identifiers, field)) is not None
            and getattr(request, field) is not None
            and field not in identity.conflicting_fields
        }
        if identity.status == "verified":
            confirmed.append(record.evidence("exact_identifier"))
            details.setdefault("matched_identifiers", shared)
        elif shared or names_are_similar(requested_name, normalize_name(record.identifiers.company_name or "")):
            evidence = record.evidence("conflicting_identifiers" if identity.conflicting_fields else "similar_name")
            if identity.conflicting_fields:
                evidence["conflicting_fields"] = identity.conflicting_fields
            possible.append(evidence)

    if confirmed:
        finding, matches = "confirmed_match", confirmed
    elif possible:
        finding, matches = "possible_match", possible
    else:
        finding, matches = "no_match", []
    details["matches"] = matches
    return PartnerSourceResult(
        source="BMF", status="checked", finding=finding, checked_at=checked_at, details=details,
    )
