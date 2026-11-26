from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.shared.enums import AuthProvider, GlobalRole, MerchantRole


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=40)
    role: GlobalRole = Field(
        default=GlobalRole.CONSUMER,
        description="CONSUMER o MERCHANT (GLOBAL_ADMIN solo por seed/admin interno).",
    )
    accept_terms: bool = Field(
        default=True,
        description=(
            "Aceptación obligatoria de Bases y Condiciones de Uso "
            "y Política de Privacidad."
        ),
    )
    terms_version: str = Field(default="1.0", max_length=24)


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class ResendCodeRequest(BaseModel):
    email: EmailStr


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    new_password: str = Field(min_length=8, max_length=128)


class OAuthLoginRequest(BaseModel):
    provider: Literal["GOOGLE", "APPLE"]
    id_token: str | None = Field(
        default=None, description="ID Token provisto por Google Sign-In o Sign in with Apple"
    )
    email: EmailStr | None = Field(
        default=None, description="Solo en modo desarrollo/sandbox cuando no hay OAuth Client ID"
    )
    full_name: str | None = Field(default=None, max_length=150)
    accept_terms: bool = Field(default=True)
    terms_version: str = Field(default="1.0", max_length=24)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class MerchantMembershipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    merchant_id: UUID
    role: MerchantRole
    is_active: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str
    phone: str | None
    global_role: GlobalRole
    auth_provider: AuthProvider
    email_verified: bool
    is_active: bool
    terms_accepted_at: datetime | None = None
    terms_version: str | None = None
    created_at: datetime | None = None
    merchant_memberships: list[MerchantMembershipOut] = []


class RegisterResponse(BaseModel):
    user: UserOut
    requires_email_verification: bool = True
    message: str
    dev_verification_code: str | None = Field(
        default=None,
        description="Solo presente en ENVIRONMENT=development para pruebas sin servidor SMTP",
    )
