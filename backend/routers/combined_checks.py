from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sqlalchemy import delete
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from api_token_auth import ApiTokenOrganization
from auth_session import CurrentUser
from database import get_session
from models import CombinedPartnerCheck, CombinedPartnerCheckSource
from partner_check_contract import (
    MultiSourceCheckResult,
    PartnerCheckInput,
    PartnerSourceResult,
    SavedMultiSourceCheckResult,
)
from partner_check_openapi import OPENAPI_RESPONSE_EXAMPLES, REQUEST_EXAMPLES
from partner_check_service import SOURCE_ADAPTERS, get_source_timeouts, run_combined_check
from permissions import require_org_permission


router = APIRouter(tags=["partner-checks"])
SessionDep = Annotated[Session, Depends(get_session)]


def _as_utc(value: datetime) -> datetime:
    # SQLite drops the offset when loading timestamps in tests. We store UTC.
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _save_combined_check(
    session: Session,
    organization_id: int,
    inputs: dict[str, str | None],
    result: MultiSourceCheckResult,
) -> None:
    with session.begin():
        session.add(CombinedPartnerCheck(
            id=result.id,
            organization_id=organization_id,
            inputs=inputs,
            completion=result.completion,
            overall_result=result.overall_result,
        ))
        session.flush()
        session.add_all([
            CombinedPartnerCheckSource(
                check_id=result.id,
                source=source.source,
                position=position,
                status=source.status,
                finding=source.finding,
                checked_at=_as_utc(source.checked_at) if source.checked_at is not None else None,
                error=source.error.model_dump() if source.error else None,
                details=source.details,
            )
            for position, source in enumerate(result.sources)
        ])


@router.post(
    "/checks",
    response_model=MultiSourceCheckResult,
    responses={200: {"content": {"application/json": {"examples": OPENAPI_RESPONSE_EXAMPLES}}}},
)
async def create_combined_check(
    body: Annotated[PartnerCheckInput, Body(openapi_examples=REQUEST_EXAMPLES)],
    request: Request,
    organization_id: ApiTokenOrganization,
    session: SessionDep,
):
    """Run the available checks and save their results for the authenticated organisation."""
    original_inputs = await request.json()
    result = await run_combined_check(body, SOURCE_ADAPTERS, get_source_timeouts())
    await run_in_threadpool(_save_combined_check, session, organization_id, original_inputs, result)
    return result


@router.get(
    "/checks/{check_id}",
    response_model=SavedMultiSourceCheckResult,
    responses={401: {"description": "A valid API token is required."}, 404: {"description": "Check not found."}},
)
def get_combined_check(check_id: UUID, organization_id: ApiTokenOrganization, session: SessionDep):
    """Retrieve saved results for the authenticated organisation without running any external checks."""
    statement = (
        select(CombinedPartnerCheck, CombinedPartnerCheckSource)
        .join(CombinedPartnerCheckSource)
        .where(CombinedPartnerCheck.id == check_id, CombinedPartnerCheck.organization_id == organization_id)
        .order_by(CombinedPartnerCheckSource.position)
    )
    rows = session.exec(statement).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Partner check not found.")

    check, _ = rows[0]
    return SavedMultiSourceCheckResult(
        id=check.id,
        completion=check.completion,
        overall_result=check.overall_result,
        inputs=check.inputs,
        checked_at=_as_utc(check.checked_at),
        sources=[
            PartnerSourceResult(
                source=source.source,
                status=source.status,
                finding=source.finding,
                checked_at=_as_utc(source.checked_at) if source.checked_at is not None else None,
                error=source.error,
                details=source.details,
            )
            for _, source in rows
        ],
    )


@router.delete("/checks/{check_id}", status_code=204)
def delete_combined_check(check_id: UUID, user: CurrentUser, session: SessionDep) -> None:
    organization_id = require_org_permission(user, "delete_checks")
    statement = (
        delete(CombinedPartnerCheck)
        .where(
            CombinedPartnerCheck.id == check_id,
            CombinedPartnerCheck.organization_id == organization_id,
        )
        .returning(CombinedPartnerCheck.id)
    )
    if session.execute(statement).scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Partner check not found.")
    session.commit()
