from datetime import UTC, datetime, timedelta
import secrets

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES, JWT_ALGORITHM, JWT_SECRET_KEY


_password_hash = PasswordHash.recommended()
_dummy_password_hash = _password_hash.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return _password_hash.verify(password, hashed_password)
    except (PwdlibError, TypeError, ValueError):
        _password_hash.verify(password, _dummy_password_hash)
        return False


def verify_unknown_user_password(password: str) -> None:
    try:
        _password_hash.verify(password, _dummy_password_hash)
    except (PwdlibError, TypeError, ValueError):
        pass


def create_access_token(user_id: int) -> str:
    issued_at = datetime.now(UTC)
    expires_at = issued_at + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": str(user_id), "iat": issued_at, "exp": expires_at},
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> int:
    payload = jwt.decode(
        token,
        JWT_SECRET_KEY,
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "iat", "exp"]},
    )
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.isascii() or not subject.isdigit():
        raise jwt.InvalidTokenError("Invalid subject")
    user_id = int(subject)
    if user_id < 1:
        raise jwt.InvalidTokenError("Invalid subject")
    return user_id