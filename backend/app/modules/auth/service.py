import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.email import send_verification_code_email
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.modules.auth.models import EmailVerificationCode, User
from app.modules.auth.schemas import (
    LoginRequest,
    OAuthLoginRequest,
    RegisterRequest,
    RegisterResponse,
    TokenPairResponse,
    UserOut,
    VerifyEmailRequest,
)
from app.shared.enums import AuthProvider, GlobalRole


def _generate_6digit_code() -> str:
    return f"{secrets.randbelow(1000000):06d}"


async def _issue_verification_code(db: AsyncSession, user: User) -> str:
    code = _generate_6digit_code()
    record = EmailVerificationCode(
        user_id=user.id,
        email=user.email,
        code=code,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    db.add(record)
    await db.flush()
    send_verification_code_email(user.email, user.full_name, code)
    return code


async def register_user(db: AsyncSession, data: RegisterRequest) -> RegisterResponse:
    if not data.accept_terms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debés aceptar las Bases y Condiciones de Uso para crear una cuenta.",
        )
    if data.role == GlobalRole.GLOBAL_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No se permite el auto-registro como Administrador Global.",
        )

    existing = (
        await db.execute(select(User).where(User.email == data.email.lower()))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta registrada con ese email.",
        )

    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        full_name=data.full_name.strip(),
        phone=data.phone,
        global_role=data.role,
        auth_provider=AuthProvider.LOCAL,
        email_verified=False,
        is_active=True,
        terms_accepted_at=datetime.now(UTC),
        terms_version=data.terms_version or "1.0",
    )
    db.add(user)
    await db.flush()

    code = await _issue_verification_code(db, user)
    await db.commit()

    profile = await get_user_profile(db, user.id)
    return RegisterResponse(
        user=UserOut.model_validate(profile),
        requires_email_verification=True,
        message="Te enviamos un código de 6 dígitos a tu correo para validar tu cuenta.",
        dev_verification_code=code if settings.ENVIRONMENT == "development" else None,
    )


async def verify_email_code(db: AsyncSession, data: VerifyEmailRequest) -> TokenPairResponse:
    email = data.email.lower()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No existe una cuenta con ese correo.",
        )

    code_row = (
        await db.execute(
            select(EmailVerificationCode)
            .where(
                EmailVerificationCode.user_id == user.id,
                EmailVerificationCode.code == data.code,
                EmailVerificationCode.used_at.is_(None),
            )
            .order_by(EmailVerificationCode.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    if code_row is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código ingresado es incorrecto.",
        )

    if code_row.expires_at < datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código expiró. Solicitá uno nuevo.",
        )

    code_row.used_at = datetime.now(UTC)
    user.email_verified = True
    await db.commit()

    user.last_login_at = datetime.now(UTC)
    await db.commit()

    return TokenPairResponse(
        access_token=create_access_token(user.id, user.global_role.value),
        refresh_token=create_refresh_token(user.id),
    )


async def resend_verification_code(db: AsyncSession, email: str) -> dict[str, str | None]:
    user = (await db.execute(select(User).where(User.email == email.lower()))).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No existe una cuenta con ese correo."
        )
    if user.email_verified:
        return {"message": "Tu cuenta ya se encuentra verificada.", "dev_verification_code": None}

    code = await _issue_verification_code(db, user)
    await db.commit()
    return {
        "message": "Enviamos un nuevo código de verificación a tu correo.",
        "dev_verification_code": code if settings.ENVIRONMENT == "development" else None,
    }


async def request_password_reset(db: AsyncSession, email: str) -> dict[str, str | None]:
    """Envía código de 6 dígitos para restablecer clave (sin exponer si el email existe)."""
    user = (await db.execute(select(User).where(User.email == email.lower()))).scalar_one_or_none()
    if user is None or not user.is_active:
        return {
            "message": (
                "Si el correo está registrado, enviamos un código de 6 dígitos "
                "para restablecer tu clave."
            ),
            "dev_verification_code": None,
        }
    code = await _issue_verification_code(db, user)
    await db.commit()
    return {
        "message": "Enviamos un código de 6 dígitos a tu correo para restablecer tu contraseña.",
        "dev_verification_code": code if settings.ENVIRONMENT == "development" else None,
    }


async def reset_password_with_code(
    db: AsyncSession, email: str, code: str, new_password: str
) -> dict[str, str]:
    user = (await db.execute(select(User).where(User.email == email.lower()))).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código ingresado es incorrecto o expiró.",
        )

    code_row = (
        await db.execute(
            select(EmailVerificationCode)
            .where(
                EmailVerificationCode.user_id == user.id,
                EmailVerificationCode.code == code,
                EmailVerificationCode.used_at.is_(None),
            )
            .order_by(EmailVerificationCode.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    if code_row is None or code_row.expires_at < datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código ingresado es incorrecto o expiró.",
        )

    code_row.used_at = datetime.now(UTC)
    user.password_hash = hash_password(new_password)
    user.email_verified = True
    await db.commit()
    return {"message": "Contraseña actualizada correctamente. Ya podés iniciar sesión."}


async def authenticate_user(db: AsyncSession, data: LoginRequest) -> TokenPairResponse:
    result = await db.execute(select(User).where(User.email == data.email.lower()))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o contraseña incorrectos.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta está desactivada.",
        )
    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Debés validar tu correo con el código de 6 dígitos antes de ingresar.",
        )

    user.last_login_at = datetime.now(UTC)
    await db.commit()

    return TokenPairResponse(
        access_token=create_access_token(user.id, user.global_role.value),
        refresh_token=create_refresh_token(user.id),
    )


async def oauth_consumer_login(db: AsyncSession, data: OAuthLoginRequest) -> TokenPairResponse:
    """Ingreso/registro de Consumidor con Google o Apple (verifica ID token en prod)."""
    provider_enum = AuthProvider.GOOGLE if data.provider == "GOOGLE" else AuthProvider.APPLE
    verified_email: str | None = None
    verified_name: str | None = None
    provider_sub: str | None = None

    if data.provider == "GOOGLE" and settings.GOOGLE_OAUTH_CLIENT_ID and data.id_token:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": data.id_token},
            )
            if resp.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token de Google inválido o expirado.",
                )
            info = resp.json()
            if info.get("aud") != settings.GOOGLE_OAUTH_CLIENT_ID:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="El token de Google no corresponde a esta aplicación.",
                )
            verified_email = str(info.get("email", "")).lower()
            verified_name = info.get("name") or verified_email.split("@")[0]
            provider_sub = str(info.get("sub", ""))
    elif settings.ENVIRONMENT == "development":
        if not data.email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="En modo desarrollo debés enviar email para simular el ingreso OAuth.",
            )
        verified_email = data.email.lower()
        verified_name = (data.full_name or verified_email.split("@")[0]).strip()
        provider_sub = f"dev-{data.provider.lower()}-{verified_email}"
    else:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=f"OAuth con {data.provider} requiere configurar las credenciales del proveedor.",
        )

    assert verified_email is not None
    user = (await db.execute(select(User).where(User.email == verified_email))).scalar_one_or_none()
    if user is None:
        if not data.accept_terms:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Debés aceptar las Bases y Condiciones de Uso para registrarte.",
            )
        user = User(
            email=verified_email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            full_name=verified_name or "Consumidor",
            global_role=GlobalRole.CONSUMER,
            auth_provider=provider_enum,
            provider_subject_id=provider_sub,
            email_verified=True,
            is_active=True,
            terms_accepted_at=datetime.now(UTC),
            terms_version=data.terms_version or "1.0",
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    else:
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="La cuenta está desactivada.",
            )
        if not user.email_verified:
            user.email_verified = True
        if not user.provider_subject_id and provider_sub:
            user.provider_subject_id = provider_sub
            user.auth_provider = provider_enum
        await db.commit()

    user.last_login_at = datetime.now(UTC)
    await db.commit()

    return TokenPairResponse(
        access_token=create_access_token(user.id, user.global_role.value),
        refresh_token=create_refresh_token(user.id),
    )


async def refresh_tokens(db: AsyncSession, refresh_token: str) -> TokenPairResponse:
    try:
        payload = decode_token(refresh_token)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token inválido o expirado.",
        ) from None

    if payload.get("type") != "refresh" or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token inválido.",
        )

    result = await db.execute(select(User).where(User.id == UUID(payload["sub"])))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active or not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario no disponible o correo no verificado.",
        )

    user.last_login_at = datetime.now(UTC)
    await db.commit()

    return TokenPairResponse(
        access_token=create_access_token(user.id, user.global_role.value),
        refresh_token=create_refresh_token(user.id),
    )


async def get_user_profile(db: AsyncSession, user_id: UUID) -> User:
    stmt = select(User).options(selectinload(User.merchant_memberships)).where(User.id == user_id)
    user = (await db.execute(stmt)).scalar_one()
    return user
