"""CLI utility to securely provision or reset a Super Admin without hardcoded credentials."""

import argparse
from datetime import datetime, timezone
import getpass
import sys
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.enums import UserRole
from app.models.user import RefreshToken, User
from app.schemas.auth import validate_password_strength
from app.services.audit_service import record_audit_log


def _apply_super_admin_config(
    db: Session,
    *,
    normalized_email: str,
    cleaned_name: str,
    password: str,
    reset_if_exists: bool,
) -> tuple[User, str]:
    existing = db.scalar(select(User).where(User.email == normalized_email))
    now = datetime.now(timezone.utc)

    if existing:
        if existing.role != UserRole.SUPER_ADMIN:
            raise ValueError(
                f"Account {normalized_email} exists with role {existing.role.value}; "
                "refusing to escalate non-Super-Admin account via CLI."
            )
        if not reset_if_exists:
            raise ValueError(f"Super Admin with email {normalized_email} already exists.")

        existing.password_hash = hash_password(password)
        if cleaned_name:
            existing.full_name = cleaned_name
        existing.is_active = True
        existing.failed_login_attempts = 0
        existing.locked_until = None
        existing.token_version = (existing.token_version or 1) + 1

        active_refresh_tokens = list(
            db.scalars(
                select(RefreshToken).where(
                    RefreshToken.user_id == existing.id,
                    RefreshToken.revoked_at.is_(None),
                )
            )
        )
        for tok in active_refresh_tokens:
            tok.revoked_at = now

        db.flush()
        record_audit_log(
            db,
            action="SUPER_ADMIN_PASSWORD_RESET_CLI",
            entity_type="user",
            entity_id=existing.id,
            actor_user_id=existing.id,
            actor_role=UserRole.SUPER_ADMIN.value,
            metadata={"email": normalized_email, "reactivated": True},
        )
        db.commit()
        db.refresh(existing)
        return existing, "reset"

    user = User(
        email=normalized_email,
        full_name=cleaned_name or "Platform Super Admin",
        password_hash=hash_password(password),
        role=UserRole.SUPER_ADMIN,
        is_active=True,
        failed_login_attempts=0,
        locked_until=None,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        action="SUPER_ADMIN_PROVISIONED_CLI",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=UserRole.SUPER_ADMIN.value,
        metadata={"email": normalized_email},
    )
    db.commit()
    db.refresh(user)
    return user, "created"


def configure_super_admin(
    email: str,
    full_name: str,
    password: str,
    *,
    reset_if_exists: bool = True,
    db: Session | None = None,
) -> tuple[User, str]:
    validate_password_strength(password)
    normalized_email = email.strip().lower()
    if not normalized_email or "@" not in normalized_email:
        raise ValueError("A valid email address is required.")
    cleaned_name = full_name.strip()

    if db is not None:
        return _apply_super_admin_config(
            db,
            normalized_email=normalized_email,
            cleaned_name=cleaned_name,
            password=password,
            reset_if_exists=reset_if_exists,
        )

    with SessionLocal() as session:
        return _apply_super_admin_config(
            session,
            normalized_email=normalized_email,
            cleaned_name=cleaned_name,
            password=password,
            reset_if_exists=reset_if_exists,
        )


def create_super_admin(email: str, full_name: str, password: str) -> None:
    """Backwards-compatible wrapper for initial Super Admin provisioning."""
    user, _ = configure_super_admin(email, full_name, password, reset_if_exists=False)
    print(f"Super Admin provisioned: {user.email}")


def main() -> None:
    parser = argparse.ArgumentParser(description="CertiChain administrative CLI")
    parser.add_argument("--email", required=True, help="Super Admin email")
    parser.add_argument("--name", default="Platform Super Admin", help="Full name")
    parser.add_argument(
        "--reset-if-exists",
        action="store_true",
        help="Reset password and reactivate account if a SUPER_ADMIN with this email already exists.",
    )
    args = parser.parse_args()

    try:
        pw1 = getpass.getpass("Enter Super Admin password (min 8 chars, upper/lower/digit): ")
        pw2 = getpass.getpass("Confirm Super Admin password: ")
        if pw1 != pw2:
            print("Error: Passwords do not match.", file=sys.stderr)
            sys.exit(1)

        reset_flag = bool(args.reset_if_exists)
        if not reset_flag:
            with SessionLocal() as check_db:
                existing = check_db.scalar(select(User).where(User.email == args.email.strip().lower()))
                if existing and existing.role == UserRole.SUPER_ADMIN:
                    ans = input(
                        f"Super Admin '{existing.email}' already exists. Reset password and unlock? [y/N]: "
                    ).strip().lower()
                    if ans not in {"y", "yes"}:
                        print("Aborted without changes.")
                        return
                    reset_flag = True

        user, action = configure_super_admin(
            args.email,
            args.name,
            pw1,
            reset_if_exists=reset_flag,
        )
        verb = "password reset and reactivated" if action == "reset" else "provisioned"
        print(f"Super Admin {verb}: {user.email} (role={user.role.value}, active={user.is_active})")
    except (KeyboardInterrupt, EOFError):
        print("\nAborted.", file=sys.stderr)
        sys.exit(1)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
