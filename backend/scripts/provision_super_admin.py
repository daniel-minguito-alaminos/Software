"""Provision a dedicated account already confirmed in the configured Supabase project."""

import argparse
from uuid import UUID

from pydantic import EmailStr, TypeAdapter
from sqlmodel import Session, select

from database import engine
from models import User, normalize_email


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("supabase_user_id", type=UUID)
    args = parser.parse_args()
    email = normalize_email(TypeAdapter(EmailStr).validate_python(args.email))

    with Session(engine) as session:
        existing = session.exec(select(User).where(
            (User.email == email) | (User.supabase_user_id == args.supabase_user_id)
        )).first()
        if existing is not None:
            if (
                existing.email == email and existing.supabase_user_id == args.supabase_user_id
                and existing.role == "super_admin" and existing.organization_id is None
                and existing.is_active and existing.is_verified
            ):
                print("Super Admin already provisioned.")
                return
            raise SystemExit("Use a dedicated Supabase identity without an existing application account.")

        session.add(User(
            email=email, supabase_user_id=args.supabase_user_id, role="super_admin", is_verified=True,
        ))
        session.commit()
        print("Super Admin provisioned.")


if __name__ == "__main__":
    main()
