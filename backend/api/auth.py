from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import Settings
from backend.database import get_db_session
from backend.dependencies import get_auth_service, get_current_user
from backend.schemas.auth import (
    AccessTokenResponse,
    AuthenticatedUser,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    RegisterRequest,
)
from backend.services.auth import (
    AuthService,
    AuthTokens,
    DuplicateEmail,
    DuplicateUsername,
    InvalidCredentials,
    InvalidRefreshToken,
    RefreshTokenReuse,
)


router = APIRouter(prefix="/api/auth", tags=["authentication"])
Session = Annotated[AsyncSession, Depends(get_db_session)]
Service = Annotated[AuthService, Depends(get_auth_service)]
CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]


def _credentials_error(
    detail: str = "Invalid authentication credentials",
) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _set_refresh_cookie(
    response: Response,
    result: AuthTokens,
    settings: Settings,
) -> None:
    max_age = max(
        0,
        int((result.refresh_expires_at - datetime.now(timezone.utc)).total_seconds()),
    )
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=result.refresh_token,
        max_age=max_age,
        expires=result.refresh_expires_at,
        path="/api/auth",
        secure=settings.refresh_cookie_secure,
        httponly=True,
        samesite=settings.refresh_cookie_samesite,
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path="/api/auth",
        secure=settings.refresh_cookie_secure,
        httponly=True,
        samesite=settings.refresh_cookie_samesite,
    )


def _token_response(result: AuthTokens) -> AccessTokenResponse:
    return AccessTokenResponse(
        access_token=result.access_token,
        expires_in=max(
            0,
            int(
                (result.access_expires_at - datetime.now(timezone.utc)).total_seconds()
            ),
        ),
    )


@router.post(
    "/register",
    response_model=AuthenticatedUser,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest,
    session: Session,
    service: Service,
) -> AuthenticatedUser:
    try:
        user = await service.register(
            session,
            email=str(payload.email),
            username=payload.username,
            password=payload.password.get_secret_value(),
        )
    except DuplicateEmail:
        raise HTTPException(
            status_code=409, detail="Email is already registered"
        ) from None
    except DuplicateUsername:
        raise HTTPException(
            status_code=409, detail="Username is already registered"
        ) from None
    return AuthenticatedUser.model_validate(user)


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session,
    service: Service,
) -> LoginResponse:
    try:
        result = await service.login(
            session,
            identifier=payload.identifier,
            password=payload.password.get_secret_value(),
        )
    except InvalidCredentials:
        raise _credentials_error() from None
    _set_refresh_cookie(response, result, request.app.state.settings)
    token = _token_response(result)
    return LoginResponse(**token.model_dump(), user=result.user)


@router.post("/refresh", response_model=AccessTokenResponse)
async def refresh(
    request: Request,
    response: Response,
    session: Session,
    service: Service,
) -> AccessTokenResponse:
    settings: Settings = request.app.state.settings
    raw_token = request.cookies.get(settings.refresh_cookie_name)
    if not raw_token:
        raise _credentials_error("Missing refresh token")
    try:
        result = await service.refresh(session, raw_token)
    except (InvalidRefreshToken, RefreshTokenReuse):
        raise _credentials_error("Invalid refresh token") from None
    _set_refresh_cookie(response, result, settings)
    return _token_response(result)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    session: Session,
    service: Service,
) -> MessageResponse:
    settings: Settings = request.app.state.settings
    raw_token = request.cookies.get(settings.refresh_cookie_name)
    if raw_token:
        await service.logout(session, raw_token)
    _clear_refresh_cookie(response, settings)
    return MessageResponse(message="Logged out")


@router.post("/logout-all", response_model=MessageResponse)
async def logout_all(
    current_user: CurrentUser,
    session: Session,
    service: Service,
) -> MessageResponse:
    await service.logout_all(session, current_user.id)
    return MessageResponse(message="All sessions revoked")


@router.get("/me", response_model=AuthenticatedUser)
async def me(current_user: CurrentUser) -> AuthenticatedUser:
    return current_user
