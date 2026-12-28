"""Secure administrative provisioning CLI script.

Usage:
    python -m scripts.create_admin --name "Admin User" --email admin@example.com
"""

import argparse
import getpass
import sys

from sqlalchemy import select

from app.database.session import get_session_factory
from app.models.entities import User
from app.security.passwords import hash_password, validate_password_strength


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision a SupportIQ administrator account.")
    parser.add_argument("--name", required=True, help="Full name of the administrator")
    parser.add_argument("--email", required=True, help="Email address of the administrator")
    parser.add_argument(
        "--password",
        required=False,
        help="Password (if omitted, prompted securely without echo)",
    )
    args = parser.parse_args()

    password = args.password or getpass.getpass("Administrator password: ")
    errors = validate_password_strength(password)
    if errors:
        print("Password validation failed:\n - " + "\n - ".join(errors), file=sys.stderr)
        return 1

    normalized_email = args.email.strip().lower()
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == normalized_email))
        if existing:
            existing.role = "admin"
            existing.is_verified = True
            existing.is_active = True
            existing.password_hash = hash_password(password)
            db.commit()
            print(f"Updated existing account '{normalized_email}' to verified admin.")
            return 0

        admin_user = User(
            full_name=args.name.strip(),
            email=normalized_email,
            password_hash=hash_password(password),
            role="admin",
            is_verified=True,
            is_active=True,
        )
        db.add(admin_user)
        db.commit()
        print(f"Provisioned verified administrator account: {normalized_email}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
