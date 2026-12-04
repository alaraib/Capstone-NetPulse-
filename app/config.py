import os
import secrets
from pathlib import Path

from dotenv import load_dotenv, set_key


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / ".env"
load_dotenv(ENV_FILE, override=False)

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "").strip()
if JWT_SECRET_KEY.lower() in {
    "generate_random_secret_locally",
    "replace-with-a-random-secret-at-least-32-characters",
}:
    JWT_SECRET_KEY = ""
if not JWT_SECRET_KEY:
    if APP_ENV in {"production", "prod"}:
        raise RuntimeError("JWT_SECRET_KEY must be configured in production")
    JWT_SECRET_KEY = secrets.token_urlsafe(64)
    try:
        descriptor = os.open(ENV_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(descriptor)
    set_key(str(ENV_FILE), "JWT_SECRET_KEY", JWT_SECRET_KEY)
    os.chmod(ENV_FILE, 0o600)
elif len(JWT_SECRET_KEY) < 32:
    raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")

_default_origins = "http://localhost:5173,http://127.0.0.1:5173"
CORS_ORIGINS = tuple(
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", _default_origins).split(",")
    if origin.strip()
)
if "*" in CORS_ORIGINS:
    raise RuntimeError("CORS_ORIGINS must list explicit origins; wildcard is not allowed")