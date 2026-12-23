"""Secure CLI script to initialize an administrator account.

Never exposes public admin registration over HTTP.

Usage (interactive password prompt — recommended):
    .venv/bin/python -m backend.scripts.create_admin \
        --full-name "Platform Admin" \
        --email admin@example.com \
        --phone "+910000000000"

Usage (non-interactive via environment variable name, keeps secrets out of argv):
    ADMIN_PASSWORD='YourStrong@Password1' \
    .venv/bin/python -m backend.scripts.create_admin \
        --full-name "Platform Admin" \
        --email admin@example.com \
        --password-env ADMIN_PASSWORD
"""

import argparse
import getpass
import os
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.database import SessionLocal, init_db
from backend.models import User, UserRole
from backend.schemas import validate_password_strength

_email_adapter = TypeAdapter(EmailStr)


def create_admin_user(
    db: Session,
    *,
    full_name: str,
    email: str,
    password: str,
    phone_number: str | None = None,
) -> User:
    """Validate inputs and create an ADMIN user record safely."""
    cleaned_name = full_name.strip()
    if len(cleaned_name) < 2:
        raise ValueError("Full name must be at least 2 characters long.")

    try:
        normalized_email = str(_email_adapter.validate_python(email.strip())).lower()
    except ValidationError as exc:
        raise ValueError("Invalid email address.") from exc

    validate_password_strength(password)

    existing = db.scalar(
        select(User).where(func.lower(User.email) == normalized_email)
    )
    if existing is not None:
        raise ValueError(
            f"A user account with email '{normalized_email}' already exists "
            f"(role={existing.role.value}). Refusing to overwrite."
        )

    admin = User(
        full_name=cleaned_name,
        email=normalized_email,
        phone_number=phone_number.strip() if phone_number else None,
        password_hash=hash_password(password),
        role=UserRole.ADMIN,
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create an administrator account securely from the command line."
    )
    parser.add_argument("--full-name", required=True, help="Administrator full name")
    parser.add_argument("--email", required=True, help="Administrator email address")
    parser.add_argument("--phone", default=None, help="Optional phone number")
    parser.add_argument(
        "--password-env",
        default=None,
        help="Name of an environment variable containing the admin password.",
    )
    args = parser.parse_args(argv)

    if args.password_env:
        password = os.getenv(args.password_env, "")
        if not password:
            print(
                f"Error: environment variable '{args.password_env}' is empty or unset.",
                file=sys.stderr,
            )
            return 1
    else:
        password = getpass.getpass("Admin password: ")
        confirm = getpass.getpass("Confirm admin password: ")
        if password != confirm:
            print("Error: passwords do not match.", file=sys.stderr)
            return 1

    init_db()
    with SessionLocal() as db:
        try:
            admin = create_admin_user(
                db,
                full_name=args.full_name,
                email=args.email,
                password=password,
                phone_number=args.phone,
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    print(f"Administrator account created successfully: id={admin.id}, email={admin.email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
