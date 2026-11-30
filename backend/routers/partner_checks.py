import asyncio
import re
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlmodel import Session, select

from auth_session import CurrentUser
from bmf import check_bmf
from database import get_session
from hfu import HfuCheckDetails, check_hfu
from models import PartnerCheck, User
from partner_check_contract import (
    AUSTRIAN_VAT_NUMBER_PATTERN,
    PartnerCheckInput,
    PartnerSourceResult,
    normalize_vat_number,
)
from partner_check_service import get_source_timeouts, run_source
from vies import check_vat_number

router = APIRouter(tags=["partner-checks"])
SessionDep = Annotated[Session, Depends(get_session)]


class PartnerCheckRequest(BaseModel):
    identifier: str


class SourceResult(BaseModel):
    name: str
    status: Literal["checked", "unavailable", "not_implemented"]
    valid: bool | None = None
    finding: Literal["confirmed_match", "possible_match", "no_match", "listed", "not_listed"] | None = None
    checked_at: datetime | None = None
    hfu_details: HfuCheckDetails | None = None


class PartnerCheckResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    identifier: str
    organization_id: int
    checked_at: datetime
    sources: list[SourceResult]


def require_organization(user: User) -> int:
    if user.organization_id is None:
        raise HTTPException(
            status_code=403,
            detail="Your account must be linked to an organization.",
        )
    return user.organization_id


async def check_manual_vies(identifier: str) -> SourceResult:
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
    return SourceResult(
        name=name,
        status="checked" if result.status == "checked" else "unavailable",
        finding=result.finding,
        checked_at=result.checked_at,
        hfu_details=hfu_details,
    )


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
    organization_id = require_organization(current_user)
    identifier = normalize_vat_number(body.identifier)

    if not re.fullmatch(AUSTRIAN_VAT_NUMBER_PATTERN, identifier):
        raise HTTPException(
            status_code=422,
            detail="Enter an Austrian VAT / UID number: ATU followed by eight digits.",
        )

    request = PartnerCheckInput(vat_number=identifier)
    timeouts = get_source_timeouts()
    vies_result, bmf_result, hfu_result = await asyncio.gather(
        check_manual_vies(identifier),
        run_source("BMF", request, check_bmf, timeouts["BMF"]),
        run_source("HFU", request, check_hfu, timeouts["HFU"]),
    )

    sources = [
        vies_result,
        manual_source_result("BMF Fake Company List", bmf_result),
        manual_source_result("HFU List", hfu_result),
        SourceResult(name="Firmenbuch", status="not_implemented"),
        SourceResult(name="GISA", status="not_implemented"),
    ]

    check = PartnerCheck(
        identifier=identifier,
        organization_id=organization_id,
        initiated_by_user_id=current_user.id,
        sources=[source.model_dump(mode="json", exclude_none=True) for source in sources],
    )
    session.add(check)
    session.commit()
    session.refresh(check)
    return check


@router.get(
    "/partner-checks",
    response_model=list[PartnerCheckResult],
    response_model_exclude_none=True,
)
def list_partner_checks(current_user: CurrentUser, session: SessionDep):
    organization_id = require_organization(current_user)
    statement = (
        select(PartnerCheck)
        .where(PartnerCheck.organization_id == organization_id)
        .order_by(PartnerCheck.checked_at.desc(), PartnerCheck.id.desc())
    )
    return session.exec(statement).all()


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
    organization_id = require_organization(current_user)
    statement = select(PartnerCheck).where(
        PartnerCheck.id == check_id,
        PartnerCheck.organization_id == organization_id,
    )
    check = session.exec(statement).first()
    if check is None:
        raise HTTPException(status_code=404, detail="Partner check not found.")
    return check
