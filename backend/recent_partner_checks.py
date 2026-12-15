import re
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlmodel import Session, select

from models import CombinedPartnerCheck, PartnerCheck
from partner_check_contract import PartnerCheckInput, PartnerIdentifiers
from partner_check_identifiers import resolve_source_identity
from routers.combined_checks import as_utc

RECENT_CHECK_WINDOW = timedelta(hours=24)
CheckKind = Literal["manual", "combined"]


class RecentCheckMatch(BaseModel):
    id: int | UUID
    kind: CheckKind
    checked_at: datetime


def saved_identifiers(check: PartnerCheck | CombinedPartnerCheck) -> PartnerIdentifiers | None:
    inputs = check.inputs
    if isinstance(check, PartnerCheck) and inputs is None:
        # Legacy manual checks stored only the primary identifier.
        key = "firmenbuch_number" if re.fullmatch(r"[0-9]{1,6}[a-z]", check.identifier, re.I) else "vat_number"
        inputs = {key: check.identifier}
    try:
        return PartnerIdentifiers.model_validate(inputs)
    except ValidationError:
        return None


def find_recent_check(
    session: Session, organization_id: int, request: PartnerCheckInput,
) -> RecentCheckMatch | None:
    now = datetime.now(timezone.utc)
    cutoff = now - RECENT_CHECK_WINDOW
    matches: list[RecentCheckMatch] = []
    sources: tuple[tuple[type[PartnerCheck] | type[CombinedPartnerCheck], CheckKind], ...] = (
        (PartnerCheck, "manual"), (CombinedPartnerCheck, "combined"),
    )
    for model, kind in sources:
        statement = (
            select(model)
            .where(
                model.organization_id == organization_id,
                model.checked_at >= cutoff,
                model.checked_at <= now,
            )
            .order_by(model.checked_at.desc(), model.id.desc())
        )
        with session.exec(statement).yield_per(100) as checks:
            for check in checks:
                identifiers = saved_identifiers(check)
                if identifiers is not None and resolve_source_identity(request, identifiers).status == "verified":
                    matches.append(RecentCheckMatch(id=check.id, kind=kind, checked_at=as_utc(check.checked_at)))
                    break
    return max(matches, key=lambda match: match.checked_at, default=None)
