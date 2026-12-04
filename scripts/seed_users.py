import os
import sys
from contextlib import contextmanager
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.config import ENV_FILE
from app.db import database, models
from app.db.models import UserRow
from app.security import hash_password

DEMO_USERS = (("admin", "admin"), ("viewer", "viewer"))
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128
PLACEHOLDER_PREFIX = "replace-locally-"


def _get_demo_passwords() -> dict[str, str]:
    passwords = {
        "admin": os.getenv("DEMO_ADMIN_PASSWORD", ""),
        "viewer": os.getenv("DEMO_VIEWER_PASSWORD", ""),
    }
    for username, password in passwords.items():
        if not password or password.lower().startswith(PLACEHOLDER_PREFIX):
            raise ValueError(
                f"Set DEMO_{username.upper()}_PASSWORD in the ignored {ENV_FILE.name} file."
            )
        if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
            raise ValueError(
                f"DEMO_{username.upper()}_PASSWORD must be 12-128 characters."
            )
    if passwords["admin"] == passwords["viewer"]:
        raise ValueError("Set different local passwords for the admin and viewer accounts.")
    return passwords


def seed_users() -> tuple[list[str], list[str]]:
    passwords = _get_demo_passwords()
    models.Base.metadata.create_all(bind=database.engine)
    inserted: list[str] = []
    skipped: list[str] = []

    with contextmanager(database.get_session)() as session:
        existing_usernames = set(
            session.scalars(select(UserRow.username))
        )
        for username, role in DEMO_USERS:
            if username in existing_usernames:
                skipped.append(username)
                continue
            session.add(
                UserRow(
                    username=username,
                    hashed_password=hash_password(passwords[username]),
                    role=role,
                    is_active=True,
                )
            )
            inserted.append(username)

    return inserted, skipped


def main() -> None:
    try:
        inserted, skipped = seed_users()
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(f"Inserted users: {inserted}; skipped existing users: {skipped}")


if __name__ == "__main__":
    main()
