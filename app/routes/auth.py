import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import ACCESS_TOKEN_EXPIRE_MINUTES
from app.db.database import get_session
from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.security import create_access_token, verify_password, verify_unknown_user_password


router = APIRouter(prefix="/auth", tags=["authentication"])
logger = structlog.get_logger("netpulse.auth")


def _invalid_login() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid username or password",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.post("/login", response_model=TokenResponse)
def login(
    credentials: LoginRequest,
    session: Session = Depends(get_session, scope="function"),
) -> TokenResponse:
    user = session.scalar(
        select(UserRow).where(UserRow.username == credentials.username)
    )
    if user is None:
        verify_unknown_user_password(credentials.password)
        raise _invalid_login()

    password_matches = verify_password(credentials.password, user.hashed_password)
    if not password_matches or not user.is_active:
        raise _invalid_login()

    logger.info("user_login_succeeded", user_id=user.id)
    return TokenResponse(
        access_token=create_access_token(user.id),
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=UserResponse)
def current_profile(user: UserRow = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(user)