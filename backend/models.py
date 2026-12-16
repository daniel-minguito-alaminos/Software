from datetime import datetime, timezone
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import CheckConstraint, DateTime, Index, UniqueConstraint
from sqlmodel import JSON, Field, SQLModel


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    return email.strip().lower()


class Organization(SQLModel, table=True):
    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("organization_number", name="uq_organizations_number"),
    )

    id: int | None = Field(default=None, primary_key=True)
    organization_number: str = Field(max_length=64)
    created_at: datetime = Field(
        default_factory=_utc_now, sa_type=DateTime(timezone=True)
    )


class User(SQLModel, table=True):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("supabase_user_id", name="uq_users_supabase_user_id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    organization_id: int | None = Field(
        default=None, foreign_key="organizations.id", ondelete="RESTRICT", index=True
    )
    supabase_user_id: UUID | None = Field(default=None)
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: str = Field(max_length=320, unique=True, index=True)
    password_hash: str | None = Field(default=None, max_length=255)
    is_verified: bool = Field(default=False)
    is_active: bool = Field(default=True)
    session_version: int = Field(default=0)
    role: str = Field(default="request_user", max_length=32)
    created_at: datetime = Field(
        default_factory=_utc_now, sa_type=DateTime(timezone=True)
    )

class ApiToken(SQLModel, table=True):
    __tablename__ = "api_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_api_tokens_token_hash"),
    )

    id: int | None = Field(default=None, primary_key=True)
    organization_id: int = Field(foreign_key="organizations.id", index=True)
    created_by_user_id: int = Field(foreign_key="users.id")
    name: str = Field(max_length=100)
    token_hash: str = Field(max_length=64)
    created_at: datetime = Field(
        default_factory=_utc_now, sa_type=DateTime(timezone=True)
    )
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    last_used_at: datetime | None = Field(
        default=None, sa_type=DateTime(timezone=True)
    )
    revoked_at: datetime | None = Field(
        default=None, sa_type=DateTime(timezone=True)
    )

class PartnerCheck(SQLModel, table=True):
    __tablename__ = "partner_checks"

    id: int | None = Field(default=None, primary_key=True)
    organization_id: int = Field(foreign_key="organizations.id", index=True)
    initiated_by_user_id: int = Field(foreign_key="users.id")
    identifier: str = Field(max_length=11)
    checked_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
    )
    sources: list[dict] = Field(sa_type=JSON)
    inputs: dict[str, str | None] | None = Field(default=None, sa_type=JSON)
    completion: str | None = Field(default=None, max_length=16)
    overall_result: str | None = Field(default=None, max_length=32)


class PartnerCheckReview(SQLModel, table=True):
    __tablename__ = "partner_check_reviews"

    check_id: int = Field(primary_key=True, foreign_key="partner_checks.id", ondelete="CASCADE")
    internal_reference: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=2000)
    updated_by_user_id: int = Field(foreign_key="users.id")
    updated_at: datetime = Field(default_factory=_utc_now, sa_type=DateTime(timezone=True))


class CombinedPartnerCheck(SQLModel, table=True):
    __tablename__ = "combined_partner_checks"
    __table_args__ = (
        Index("ix_combined_partner_checks_org_checked_at", "organization_id", "checked_at"),
    )

    id: UUID = Field(primary_key=True)
    organization_id: int = Field(foreign_key="organizations.id")
    checked_at: datetime = Field(default_factory=_utc_now, sa_type=DateTime(timezone=True))
    inputs: dict[str, str | None] = Field(sa_type=JSON)
    completion: str = Field(max_length=16)
    overall_result: str = Field(max_length=32)


class CombinedPartnerCheckSource(SQLModel, table=True):
    __tablename__ = "combined_partner_check_sources"

    check_id: UUID = Field(
        primary_key=True, foreign_key="combined_partner_checks.id", ondelete="CASCADE",
    )
    source: str = Field(primary_key=True, max_length=32)
    position: int
    status: str = Field(max_length=32)
    finding: str | None = Field(default=None, max_length=32)
    checked_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    error: dict[str, str] | None = Field(default=None, sa_type=JSON)
    details: dict[str, JsonValue] | None = Field(default=None, sa_type=JSON)



class BmfDataset(SQLModel, table=True):
    __tablename__ = "bmf_dataset"
    __table_args__ = (CheckConstraint("id = 1", name="ck_bmf_dataset_singleton"),)

    id: int = Field(default=1, primary_key=True)
    imported_at: datetime = Field(sa_type=DateTime(timezone=True))
    records: list[dict] = Field(sa_type=JSON)
