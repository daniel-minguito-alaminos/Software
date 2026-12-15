import asyncio
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, ValidationError
from sqlmodel import Session, select

from auth_session import CurrentUser
from bmf import check_bmf
from database import get_session
from firmenbuch import FirmenbuchDetails, check_firmenbuch
from gisa import GisaLicence, check_gisa
from hfu import HfuCheckDetails, check_hfu
from models import PartnerCheck, User
from partner_check_contract import (
    AUSTRIAN_VAT_NUMBER_PATTERN,
    REVIEW_FINDINGS,
    IDENTITY_REVIEW_ERRORS,
    PartnerCheckInput,
    PartnerSourceError,
    PartnerSourceResult,
    SavedMultiSourceCheckResult,
    normalize_vat_number,
)
from partner_check_service import get_source_timeouts, run_source
from permissions import require_org_permission
from routers.combined_checks import read_saved_combined_check
from routers.housekeeping import delete_checks
from recent_partner_checks import CheckKind, RecentCheckMatch, find_recent_check
from vies import check_vat_number

router = APIRouter(tags=["partner-checks"])
SessionDep = Annotated[Session, Depends(get_session)]


class PartnerCheckRequest(BaseModel):
    identifier: str | None = None
    firmenbuch_number: str | None = None


class SourceResult(BaseModel):
    name: str
    status: Literal["checked", "missing_input", "unavailable", "not_implemented"]
    valid: bool | None = None
    finding: Literal[
        "confirmed_match", "possible_match", "no_match", "listed", "not_listed",
        "active", "inactive", "no_record", "ambiguous_match", "unknown", "found",
    ] | None = None
    checked_at: datetime | None = None
    hfu_details: HfuCheckDetails | None = None
    firmenbuch_details: FirmenbuchDetails | None = None
    gisa_licences: list[GisaLicence] | None = None
    error: PartnerSourceError | None = None


class PartnerCheckResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    identifier: str
    organization_id: int
    checked_at: datetime
    sources: list[SourceResult]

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
async def check_manual_vies(identifier: str | None) -> SourceResult:
    if identifier is None:
        return SourceResult(name="VIES", status="missing_input")
    try:
        valid = await check_vat_number(identifier)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        return SourceResult(name="VIES", status="unavailable")
    return SourceResult(name="VIES", status="checked", valid=valid)


def manual_source_result(name: str, result: PartnerSourceResult) -> SourceResult:
    hfu_details = None
    if result.source == "HFU" and result.status == "checked":
        hfu_details = HfuCheckDetails.model_validate(result.details)
    details = result.details or {}
    return SourceResult(
        name=name,
        status=result.status,
        finding=result.finding,
        checked_at=result.checked_at,
        hfu_details=hfu_details,
        firmenbuch_details=(
            details if result.source == "Firmenbuch" and "lookup_identifier" in details else None
        ),
        gisa_licences=details.get("licences") if result.source == "GISA" else None,
        error=result.error if result.source in {"Firmenbuch", "GISA"} else None,
    )


def parse_check_inputs(body: PartnerCheckRequest) -> PartnerCheckInput:
    identifier = normalize_vat_number(body.identifier) if body.identifier is not None else None

    if identifier is not None and not re.fullmatch(AUSTRIAN_VAT_NUMBER_PATTERN, identifier):
        raise HTTPException(
            status_code=422,
            detail="Enter an Austrian VAT / UID number: ATU followed by eight digits.",
        )

    if identifier is None and body.firmenbuch_number is None:
        raise HTTPException(status_code=422, detail="Enter an Austrian VAT / UID or Firmenbuch number.")

    try:
        return PartnerCheckInput(vat_number=identifier, firmenbuch_number=body.firmenbuch_number)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail="Enter a valid Firmenbuch number, for example 34160k.",
        ) from exc


class RecentCheckResponse(BaseModel):
    match: RecentCheckMatch | None


class OpenRecentCheckRequest(PartnerCheckRequest):
    id: PositiveInt | UUID
    kind: CheckKind


@router.post("/partner-check/recent", response_model=RecentCheckResponse)
def preview_recent_check(body: PartnerCheckRequest, current_user: CurrentUser, session: SessionDep):
    organization_id = require_org_permission(current_user, "run_checks")
    return RecentCheckResponse(match=find_recent_check(session, organization_id, parse_check_inputs(body)))


@router.post(
    "/partner-check/recent/details",
    response_model=PartnerCheckResult | SavedMultiSourceCheckResult,
    response_model_exclude_none=True,
)
def open_recent_check(body: OpenRecentCheckRequest, current_user: CurrentUser, session: SessionDep):
    organization_id = require_org_permission(current_user, "run_checks")
    match = find_recent_check(session, organization_id, parse_check_inputs(body))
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
    session: SessionDep,
):
    organization_id = require_org_permission(current_user, "run_checks")
    request = parse_check_inputs(body)
    identifier = request.vat_number
    timeouts = get_source_timeouts()
    vies_result, bmf_result, hfu_result, firmenbuch_result, gisa_result = await asyncio.gather(
        check_manual_vies(identifier),
        run_source("BMF", request, check_bmf, timeouts["BMF"]),
        run_source("HFU", request, check_hfu, timeouts["HFU"]),
        run_source("Firmenbuch", request, check_firmenbuch, timeouts["Firmenbuch"]),
        run_source("GISA", request, check_gisa, timeouts["GISA"]),
    )

    sources = [
        vies_result,
        manual_source_result("BMF Fake Company List", bmf_result),
        manual_source_result("HFU List", hfu_result),
        manual_source_result("Firmenbuch", firmenbuch_result),
        manual_source_result("GISA", gisa_result),
    ]

    check = PartnerCheck(
        identifier=identifier or request.firmenbuch_number,
        organization_id=organization_id,
        initiated_by_user_id=current_user.id,
        sources=[source.model_dump(mode="json", exclude_none=True) for source in sources],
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
            if get_overall_result(check.sources) == overall_result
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


class DeletePartnerChecksRequest(BaseModel):
    ids: list[PositiveInt] = Field(min_length=1, max_length=100)


@router.post("/partner-checks/delete", status_code=204)
def delete_partner_checks(
    body: DeletePartnerChecksRequest, current_user: CurrentUser, session: SessionDep,
) -> None:
    organization_id = require_org_permission(current_user, "delete_checks")
    delete_checks(session, organization_id, manual_ids=set(body.ids), combined_ids=set())
