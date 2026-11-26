from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_rate_limit
from app.modules.auth import service
from app.modules.auth.models import User
from app.modules.auth.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    OAuthLoginRequest,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    ResendCodeRequest,
    ResetPasswordRequest,
    TokenPairResponse,
    UserOut,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: Request,
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> RegisterResponse:
    """Registra una cuenta (Consumidor o Comercio) y envía código de 6 dígitos al correo."""
    await enforce_rate_limit(request, scope="auth_register", max_requests=10, window_seconds=900)
    return await service.register_user(db, payload)


@router.post("/verify-email", response_model=TokenPairResponse)
async def verify_email(
    request: Request,
    payload: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    """Valida el código enviado al correo y devuelve tokens JWT para iniciar sesión."""
    await enforce_rate_limit(
        request,
        scope="auth_verify_email",
        max_requests=6,
        window_seconds=900,
        identifier=payload.email,
    )
    return await service.verify_email_code(db, payload)


@router.post("/resend-code")
async def resend_code(
    request: Request,
    payload: ResendCodeRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str | None]:
    await enforce_rate_limit(
        request,
        scope="auth_resend_code",
        max_requests=5,
        window_seconds=900,
        identifier=payload.email,
    )
    return await service.resend_verification_code(db, payload.email)


@router.post("/oauth", response_model=TokenPairResponse)
async def oauth_login(
    request: Request,
    payload: OAuthLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    """Ingreso de Consumidor mediante Google o Apple."""
    await enforce_rate_limit(request, scope="auth_oauth", max_requests=15, window_seconds=300)
    return await service.oauth_consumer_login(db, payload)


@router.post("/login", response_model=TokenPairResponse)
async def login(
    request: Request,
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    await enforce_rate_limit(
        request,
        scope="auth_login",
        max_requests=12,
        window_seconds=300,
        identifier=payload.email,
    )
    return await service.authenticate_user(db, payload)


@router.post("/refresh", response_model=TokenPairResponse)
async def refresh(
    request: Request,
    payload: RefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenPairResponse:
    await enforce_rate_limit(request, scope="auth_refresh", max_requests=30, window_seconds=300)
    return await service.refresh_tokens(db, payload.refresh_token)


@router.post("/forgot-password")
async def forgot_password(
    request: Request,
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str | None]:
    """Solicita un código de 6 dígitos por correo para restablecer la contraseña."""
    await enforce_rate_limit(
        request,
        scope="auth_forgot_password",
        max_requests=5,
        window_seconds=900,
        identifier=payload.email,
    )
    return await service.request_password_reset(db, payload.email)


@router.post("/reset-password")
async def reset_password(
    request: Request,
    payload: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Restablece la contraseña validando el código de 6 dígitos enviado al correo."""
    await enforce_rate_limit(
        request,
        scope="auth_reset_password",
        max_requests=6,
        window_seconds=900,
        identifier=payload.email,
    )
    return await service.reset_password_with_code(
        db, email=payload.email, code=payload.code, new_password=payload.new_password
    )


@router.get("/me", response_model=UserOut)
async def me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    profile = await service.get_user_profile(db, current_user.id)
    return UserOut.model_validate(profile)
