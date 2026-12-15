from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from auth_session import CurrentUser
from database import get_session
from models import User, normalize_email
from permissions import require_org_permission, require_permission
from supabase_auth import send_registration_invite

router = APIRouter(tags=["users"])
SessionDep = Annotated[Session, Depends(get_session)]
MemberRole = Literal["request_user", "review_user"]
MEMBER_ROLES = ("request_user", "review_user")


class InviteMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    role: MemberRole


class MemberRead(BaseModel):
    id: int
    email: str
    role: str
    organization_id: int | None
    is_active: bool
    is_verified: bool


@router.get("/organization/users", response_model=list[MemberRead])
def list_members(admin: CurrentUser, session: SessionDep):
    organization_id = require_org_permission(admin, "manage_members")
    return session.exec(
        select(User)
        .where(User.organization_id == organization_id, User.is_active.is_(True))
        .order_by(User.email)
    ).all()


@router.post("/organization/users", response_model=MemberRead, status_code=201)
def add_member(body: InviteMember, admin: CurrentUser, session: SessionDep):
    organization_id = require_org_permission(admin, "manage_members")
    email = normalize_email(str(body.email))
    duplicate = HTTPException(status_code=409, detail="This email is already registered.")
    user = session.exec(select(User).where(User.email == email).with_for_update()).first()

    if user is not None:
        if user.organization_id != organization_id or user.is_active or user.role not in MEMBER_ROLES:
            raise duplicate
        user.is_active = True
        user.role = body.role
    else:
        user = User(email=email, organization_id=organization_id, role=body.role)
        session.add(user)

    try:
        session.flush()
        if user.supabase_user_id is None and user.password_hash is None:
            user.supabase_user_id = send_registration_invite(email)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise duplicate from exc

    session.refresh(user)
    return user


@router.delete("/organization/users/{user_id}", status_code=204)
def remove_member(user_id: int, admin: CurrentUser, session: SessionDep) -> None:
    organization_id = require_org_permission(admin, "manage_members")
    user = session.exec(
        select(User)
        .where(User.id == user_id, User.organization_id == organization_id, User.is_active.is_(True))
        .with_for_update()
    ).first()

    if user is None:
        raise HTTPException(status_code=404, detail="User not found in your organization.")
    if user.role not in MEMBER_ROLES:
        raise HTTPException(status_code=403, detail="You cannot remove this user.")

    user.is_active = False
    user.session_version += 1
    session.commit()


@router.get("/system/users", response_model=list[MemberRead])
def list_system_users(admin: CurrentUser, session: SessionDep):
    require_permission(admin, "view_system_users")
    return session.exec(select(User).order_by(User.id)).all()
