import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, JsonValue, PositiveInt, ValidationError, field_validator, model_validator
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from auth_session import CurrentUser
from check_report import render_check_report
from database import get_session
from firmenbuch import FirmenbuchDetails
from gisa import GisaLicence
from hfu import HfuCheckDetails
from models import PartnerCheck, PartnerCheckReview, User
from partner_check_contract import (
    AUSTRIAN_VAT_NUMBER_PATTERN,
    CheckCompletion,
    CheckOutcome,
    REVIEW_FINDINGS,
    IDENTITY_REVIEW_ERRORS,
    PartnerCheckInput,
    PartnerIdentifiers,
    PartnerSourceError,
    PartnerSourceResult,
    SavedMultiSourceCheckResult,
    SourceName,
    summarize_source_results,
)
from partner_check_service import SOURCE_ADAPTERS, bind_bmf_dataset, collect_source_results, get_source_timeouts
from permissions import require_org_permission
from routers.combined_checks import read_saved_combined_check
from routers.housekeeping import delete_checks
from recent_partner_checks import CheckKind, RecentCheckMatch, find_recent_check

router = APIRouter(tags=["partner-checks"])
SessionDep = Annotated[Session, Depends(get_session)]


def get_check_organization(current_user: CurrentUser) -> int:
    return require_org_permission(current_user, "run_checks")


CheckOrganization = Annotated[int, Depends(get_check_organization)]


class PartnerCheckRequest(BaseModel):
    identifier: str | None = None
    firmenbuch_number: str | None = None

    @field_validator("identifier")
    @classmethod
    def validate_uid(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        message = "Enter an Austrian VAT / UID number: ATU followed by eight digits."
        try:
            uid = PartnerIdentifiers(vat_number=value).vat_number
        except ValidationError as exc:
            raise ValueError(message) from exc
        if uid is None or not re.fullmatch(AUSTRIAN_VAT_NUMBER_PATTERN, uid):
            raise ValueError(message)
        return uid

    @field_validator("firmenbuch_number")
    @classmethod
    def validate_firmenbuch(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        try:
            return PartnerIdentifiers(firmenbuch_number=value).firmenbuch_number
        except ValidationError as exc:
            raise ValueError("Enter a valid Firmenbuch number, for example 34160k.") from exc

    @model_validator(mode="after")
    def require_identifier(self) -> Self:
        if self.identifier is None and self.firmenbuch_number is None:
            raise ValueError("Enter an Austrian VAT / UID or Firmenbuch number.")
        return self

    def to_check_input(self) -> PartnerCheckInput:
        return PartnerCheckInput(vat_number=self.identifier, firmenbuch_number=self.firmenbuch_number)


class SourceResult(BaseModel):
    name: str
    source: SourceName | None = None
    status: Literal["checked", "missing_input", "unavailable", "not_implemented"]
    valid: bool | None = None
    finding: Literal[
        "valid", "invalid", "confirmed_match", "possible_match", "no_match", "listed", "not_listed",
        "active", "inactive", "no_record", "ambiguous_match", "unknown", "found",
    ] | None = None
    checked_at: datetime | None = None
    hfu_details: HfuCheckDetails | None = None
    firmenbuch_details: FirmenbuchDetails | None = None
    gisa_licences: list[GisaLicence] | None = None
    error: PartnerSourceError | None = None
    details: dict[str, JsonValue] | None = None


class PartnerCheckResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    identifier: str
    organization_id: int
    checked_at: datetime
    sources: list[SourceResult]
    completion: CheckCompletion | None = None
    overall_result: CheckOutcome | None = None

class HistoryUser(BaseModel):
    id: int
    name: str
def get_company_name(sources: list[dict]) -> str | None:
    for source in sources:
        if source.get("name") == "Firmenbuch":
            details = source.get("firmenbuch_details") or {}
            company = details.get("company") or {}
            return company.get("company_name")

    return None

def get_overall_result(sources: list[dict]) -> str:
    # Check whether all five sources were successfully checked
    all_checked = (
        len(sources) == 5
        and all(source.get("status") == "checked" for source in sources)
    )
    for source in sources:
        finding = source.get("finding")
        if source.get("name") == "VIES":
            if source.get("status") == "checked":
                if source.get("valid") is False:
                    return "review_required"
                if source.get("valid") is None:
                    all_checked = False
        if finding in REVIEW_FINDINGS:
            return "review_required"
        error = source.get("error")
        if isinstance(error, dict):
            if error.get("code") in IDENTITY_REVIEW_ERRORS:
                return "review_required"
        if (
            source.get("status") == "checked"
            and source.get("name") != "VIES"
            and finding is None
        ):
            all_checked = False

    if all_checked:
        return "no_findings"

    return "inconclusive"
SOURCE_DISPLAY_NAMES = {"BMF": "BMF Fake Company List", "HFU": "HFU List"}


def manual_source_result(result: PartnerSourceResult) -> SourceResult:
    details = result.details or {}
    return SourceResult(
        **result.model_dump(),
        name=SOURCE_DISPLAY_NAMES.get(result.source, result.source),
        valid=result.finding == "valid" if result.source == "VIES" and result.status == "checked" else None,
        hfu_details=result.details if result.source == "HFU" and result.status == "checked" else None,
        firmenbuch_details=(
            details if result.source == "Firmenbuch" and "lookup_identifier" in details else None
        ),
        gisa_licences=details.get("licences") if result.source == "GISA" else None,
    )


class RecentCheckResponse(BaseModel):
    match: RecentCheckMatch | None


class OpenRecentCheckRequest(PartnerCheckRequest):
    id: PositiveInt | UUID
    kind: CheckKind


@router.post("/partner-check/recent", response_model=RecentCheckResponse)
def preview_recent_check(body: PartnerCheckRequest, organization_id: CheckOrganization, session: SessionDep):
    return RecentCheckResponse(match=find_recent_check(session, organization_id, body.to_check_input()))


@router.post(
    "/partner-check/recent/details",
    response_model=PartnerCheckResult | SavedMultiSourceCheckResult,
    response_model_exclude_none=True,
)
def open_recent_check(body: OpenRecentCheckRequest, organization_id: CheckOrganization, session: SessionDep):
    match = find_recent_check(session, organization_id, body.to_check_input())
    if match is None or match.kind != body.kind or match.id != body.id:
        raise HTTPException(status_code=404, detail="Partner check not found.")
    if isinstance(match.id, UUID):
        return read_saved_combined_check(match.id, organization_id, session)
    return read_saved_manual_check(match.id, organization_id, session)


@router.post(
    "/partner-check",
    response_model=PartnerCheckResult,
    response_model_exclude_none=True,
)
async def check_partner(
    body: PartnerCheckRequest,
    current_user: CurrentUser,
    organization_id: CheckOrganization,
    session: SessionDep,
):
    request = body.to_check_input()
    identifier = request.vat_number
    sources = await collect_source_results(
        request, bind_bmf_dataset(session, SOURCE_ADAPTERS), get_source_timeouts(),
    )
    completion, overall_result = summarize_source_results(sources)

    check = PartnerCheck(
        identifier=identifier or request.firmenbuch_number,
        organization_id=organization_id,
        initiated_by_user_id=current_user.id,
        sources=[manual_source_result(source).model_dump(mode="json", exclude_none=True) for source in sources],
        completion=completion,
        overall_result=overall_result,
        inputs=request.model_dump(exclude_none=True),
    )
    session.add(check)
    session.commit()
    session.refresh(check)
    return check


@router.get(
    "/partner-checks/users",
    response_model=list[HistoryUser],
)
def list_history_users(
    current_user: CurrentUser,
    session: SessionDep,
):
    organization_id = require_org_permission(current_user, "review_checks")
    statement = (
        select(User)
        .where(User.organization_id == organization_id)
        .order_by(User.first_name, User.last_name, User.id)
    )

    users = session.exec(statement).all()
    return [
        HistoryUser(
            id=user.id,
            name=(
                f"{user.first_name or ''} {user.last_name or ''}".strip()
                or user.email
            ),
        )
        for user in users
    ]
@router.get(
    "/partner-checks",
    response_model=list[PartnerCheckResult],
    response_model_exclude_none=True,
)
def list_partner_checks(
    current_user: CurrentUser,
    session: SessionDep,
    search: str | None = Query(default=None, max_length=100),
    date_from: date | None = None,
    date_to: date | None = None,
    initiated_by_user_id: int | None = Query(default=None, gt=0),
    overall_result: Literal[
        "no_findings", "review_required", "inconclusive"
    ] | None = None,
):
    organization_id = require_org_permission(current_user, "review_checks")
    statement = select(PartnerCheck).where(
        PartnerCheck.organization_id == organization_id
    )
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=422,
            detail="Start date cannot be after end date.",
        )
    if date_from:
        start = datetime.combine(date_from, time.min)
        statement = statement.where(
            PartnerCheck.checked_at >= start
        )
    if date_to:
        end = datetime.combine(date_to + timedelta(days=1), time.min)
        statement = statement.where(
            PartnerCheck.checked_at < end
        )
    if initiated_by_user_id is not None:
        statement = statement.where(
            PartnerCheck.initiated_by_user_id == initiated_by_user_id
        )
    statement = statement.order_by(
        PartnerCheck.checked_at.desc(),
        PartnerCheck.id.desc(),
    )

    checks = session.exec(statement).all()
    if search and search.strip():
        search_text = search.strip().casefold()

        checks = [
            check for check in checks
            if search_text in check.identifier.casefold()
            or search_text in (
                get_company_name(check.sources) or ""
            ).casefold()
        ]
    if overall_result is not None:
        checks = [
            check for check in checks
            if (check.overall_result or get_overall_result(check.sources)) == overall_result
        ]

    return checks


@router.get(
    "/partner-checks/{check_id}",
    response_model=PartnerCheckResult,
    response_model_exclude_none=True,
)
def get_partner_check(
    check_id: int,
    current_user: CurrentUser,
    session: SessionDep,
):
    organization_id = require_org_permission(current_user, "review_checks")
    return read_saved_manual_check(check_id, organization_id, session)


def read_saved_manual_check(check_id: int, organization_id: int, session: Session) -> PartnerCheck:
    statement = select(PartnerCheck).where(
        PartnerCheck.id == check_id,
        PartnerCheck.organization_id == organization_id,
    )
    check = session.exec(statement).first()
    if check is None:
        raise HTTPException(status_code=404, detail="Partner check not found.")
    return check


@router.get(
    "/partner-checks/{check_id}/report",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def download_partner_check_report(
    check_id: int, current_user: CurrentUser, session: SessionDep, language: Literal["en", "de"] = "en",
) -> Response:
    organization_id = require_org_permission(current_user, "review_checks")
    check = read_saved_manual_check(check_id, organization_id, session)
    initiator = session.get(User, check.initiated_by_user_id)
    email = initiator.email if initiator and initiator.organization_id == organization_id else None
    return Response(
        render_check_report(check, language, email),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="partner-check-{check.id}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    internal_reference: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=2000)


class ReviewResult(ReviewInput):
    model_config = ConfigDict(from_attributes=True)

    updated_at: datetime | None = None


@router.get("/partner-checks/{check_id}/review", response_model=ReviewResult)
def read_partner_check_review(check_id: int, current_user: CurrentUser, session: SessionDep) -> ReviewResult:
    organization_id = require_org_permission(current_user, "review_checks")
    read_saved_manual_check(check_id, organization_id, session)
    review = session.get(PartnerCheckReview, check_id)
    return ReviewResult.model_validate(review) if review else ReviewResult()


@router.put("/partner-checks/{check_id}/review", response_model=ReviewResult)
def save_partner_check_review(
    check_id: int, body: ReviewInput, current_user: CurrentUser, session: SessionDep,
) -> ReviewResult:
    organization_id = require_org_permission(current_user, "review_checks")
    read_saved_manual_check(check_id, organization_id, session)

    fields = {
        "internal_reference": body.internal_reference or None,
        "note": body.note or None,
        "updated_by_user_id": current_user.id,
        "updated_at": datetime.now(timezone.utc),
    }
    insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else postgres_insert
    statement = (
        insert(PartnerCheckReview)
        .values(check_id=check_id, **fields)
        .on_conflict_do_update(index_elements=[PartnerCheckReview.check_id], set_=fields)
        .returning(PartnerCheckReview)
    )
    try:
        review = session.execute(statement).scalar_one()
        result = ReviewResult.model_validate(review)
        session.commit()
    except IntegrityError:
        session.rollback()
        # The selected check may have been deleted by housekeeping while saving.
        read_saved_manual_check(check_id, organization_id, session)
        raise
    return result


class DeletePartnerChecksRequest(BaseModel):
    ids: list[PositiveInt] = Field(min_length=1, max_length=100)


@router.post("/partner-checks/delete", status_code=204)
def delete_partner_checks(
    body: DeletePartnerChecksRequest, current_user: CurrentUser, session: SessionDep,
) -> None:
    organization_id = require_org_permission(current_user, "delete_checks")
    delete_checks(session, organization_id, manual_ids=set(body.ids), combined_ids=set())
