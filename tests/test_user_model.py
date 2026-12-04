from datetime import UTC

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse


def test_username_is_unique_and_indexed(session_factory) -> None:
    with session_factory.begin() as session:
        session.add(
            UserRow(
                username="ops-user",
                hashed_password="argon2$example-hash",
                role="admin",
            )
        )

    with session_factory() as session:
        session.add(
            UserRow(
                username="ops-user",
                hashed_password="another-hash",
                role="viewer",
            )
        )
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        indexes = inspect(session.bind).get_indexes("users")
        username_index = next(index for index in indexes if index["name"] == "ix_users_username")
        assert bool(username_index["unique"])


def test_role_constraint_rejects_unknown_role(session_factory) -> None:
    with session_factory() as session:
        session.add(
            UserRow(
                username="ops-user",
                hashed_password="argon2$example-hash",
                role="superuser",
            )
        )
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_user_response_never_exposes_password_hash(session_factory) -> None:
    with session_factory.begin() as session:
        session.add(
            UserRow(
                username="safe-user",
                hashed_password="argon2$must-not-be-returned",
                role="viewer",
            )
        )

    with session_factory() as session:
        row = session.query(UserRow).filter_by(username="safe-user").one()
        response = UserResponse.model_validate(row)

    assert response.username == "safe-user"
    assert response.role == "viewer"
    assert response.created_at.utcoffset().total_seconds() == 0
    assert "hashed_password" not in response.model_dump()
    assert "argon2$must-not-be-returned" not in response.model_dump_json()


def test_login_and_token_schemas_are_typed_and_safe() -> None:
    login = LoginRequest(username="ops-user", password="not-a-real-password")
    token = TokenResponse(access_token="example-token", expires_in=900)

    assert login.username == "ops-user"
    assert token.token_type == "bearer"
    assert "password" not in UserResponse.model_fields
    assert "hashed_password" not in UserResponse.model_fields