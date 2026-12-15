from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, PositiveInt, model_validator
from sqlalchemy import delete
from sqlmodel import Session, select

from auth_session import CurrentUser
from database import get_session
from models import CombinedPartnerCheck, PartnerCheck
from permissions import require_org_permission

router = APIRouter(prefix="/housekeeping", tags=["housekeeping"])
SessionDep = Annotated[Session, Depends(get_session)]
MAX_CHECKS_PER_DELETION = 100


class SavedCheckSummary(BaseModel):
    id: int | UUID
    kind: Literal["manual", "combined"]
    identifier: str | None
    checked_at: datetime


class DeleteChecksRequest(BaseModel):
    manual_ids: list[PositiveInt] = Field(default_factory=list, max_length=MAX_CHECKS_PER_DELETION)
    combined_ids: list[UUID] = Field(default_factory=list, max_length=MAX_CHECKS_PER_DELETION)

    @model_validator(mode="after")
    def validate_selection(self):
        count = len(self.manual_ids) + len(self.combined_ids)
        if not 1 <= count <= MAX_CHECKS_PER_DELETION:
            raise ValueError(f"Select between 1 and {MAX_CHECKS_PER_DELETION} checks.")
        return self


@router.get("/checks", response_model=list[SavedCheckSummary])
def list_saved_checks(user: CurrentUser, session: SessionDep):
    organization_id = require_org_permission(user, "delete_checks")
    manual = session.exec(
        select(PartnerCheck.id, PartnerCheck.identifier, PartnerCheck.checked_at)
        .where(PartnerCheck.organization_id == organization_id)
    ).all()
    combined = session.exec(
        select(CombinedPartnerCheck.id, CombinedPartnerCheck.inputs, CombinedPartnerCheck.checked_at)
        .where(CombinedPartnerCheck.organization_id == organization_id)
    ).all()
    records = [
        SavedCheckSummary(id=id, kind="manual", identifier=identifier, checked_at=checked_at)
        for id, identifier, checked_at in manual
    ] + [
        SavedCheckSummary(
            id=id, kind="combined", checked_at=checked_at,
            identifier=next(
                (inputs[key] for key in ("vat_number", "firmenbuch_number", "gisa_number", "company_name")
                 if inputs.get(key)), None,
            ),
        )
        for id, inputs, checked_at in combined
    ]
    return sorted(
        records,
        key=lambda row: (row.checked_at.replace(tzinfo=row.checked_at.tzinfo or timezone.utc), str(row.id)),
        reverse=True,
    )


def delete_checks(
    session: Session, organization_id: int, *, manual_ids: set[int], combined_ids: set[UUID],
) -> None:
    for model, ids in ((PartnerCheck, manual_ids), (CombinedPartnerCheck, combined_ids)):
        if not ids:
            continue
        statement = (
            delete(model)
            .where(model.organization_id == organization_id, model.id.in_(ids))
            .returning(model.id)
        )
        if set(session.execute(statement).scalars()) != ids:
            session.rollback()
            raise HTTPException(status_code=404, detail="Partner check not found.")
    # Manual evidence is on the parent row. Combined evidence is removed by ON DELETE CASCADE.
    session.commit()


@router.post("/checks/delete", status_code=204)
def delete_saved_checks(body: DeleteChecksRequest, user: CurrentUser, session: SessionDep) -> None:
    organization_id = require_org_permission(user, "delete_checks")
    delete_checks(
        session, organization_id, manual_ids=set(body.manual_ids), combined_ids=set(body.combined_ids),
    )
