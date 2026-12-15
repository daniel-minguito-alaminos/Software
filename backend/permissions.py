from typing import Literal

from fastapi import HTTPException

from models import User

Permission = Literal[
    "run_checks", "review_checks", "manage_members", "view_system_users",
    "manage_api_tokens", "delete_checks",
]

ROLE_PERMISSIONS: dict[str, tuple[Permission, ...]] = {
    "super_admin": ("view_system_users",),
    "org_admin": (
        "run_checks", "review_checks", "manage_members", "manage_api_tokens", "delete_checks",
    ),
    "request_user": ("run_checks",),
    "review_user": ("review_checks",),
}


def user_permissions(user: User) -> tuple[Permission, ...]:
    if user.role == "super_admin":
        return ROLE_PERMISSIONS[user.role] if user.organization_id is None else ()
    if user.organization_id is None:
        return ()
    return ROLE_PERMISSIONS.get(user.role, ())


def require_permission(user: User, permission: Permission) -> None:
    if permission not in user_permissions(user):
        raise HTTPException(status_code=403, detail="You do not have permission to perform this action.")


def require_org_permission(user: User, permission: Permission) -> int:
    require_permission(user, permission)
    if user.organization_id is None:
        raise HTTPException(status_code=403, detail="Your account must be linked to an organization.")
    return user.organization_id
