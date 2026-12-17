"""CLI utility to provision an initial Super Admin without hardcoded credentials."""

import argparse
import getpass
from sqlalchemy import select

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.enums import UserRole
from app.models.user import User


def create_super_admin(email: str, full_name: str, password: str) -> None:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")

    with SessionLocal() as db:
        normalized_email = email.strip().lower()
        existing = db.scalar(select(User).where(User.email == normalized_email))
        if existing:
            raise ValueError(f"User with email {normalized_email} already exists.")

        user = User(
            email=normalized_email,
            full_name=full_name.strip(),
            password_hash=hash_password(password),
            role=UserRole.SUPER_ADMIN,
            is_active=True,
        )
        db.add(user)
        db.commit()
        print(f"Super Admin provisioned: {normalized_email}")


def main() -> None:
    parser = argparse.ArgumentParser(description="CertiChain administrative CLI")
    parser.add_argument("--email", required=True, help="Super Admin email")
    parser.add_argument("--name", required=True, help="Full name")
    args = parser.parse_args()
    password = getpass.getpass("Enter Super Admin password (min 8 chars): ")
    create_super_admin(args.email, args.name, password)


if __name__ == "__main__":
    main()
