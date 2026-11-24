from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_FERNET_PLACEHOLDER = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "DondeCompro API"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # PostgreSQL + PostGIS
    DATABASE_URL: str = (
        "postgresql+asyncpg://dondecompro:dondecompro_dev_pass@localhost:5432/dondecompro"
    )

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Security / JWT
    JWT_SECRET_KEY: str = "CHANGE_ME_SUPER_SECRET_KEY_FOR_DEV_ONLY_32CHARS"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Fernet key for Mercado Pago OAuth tokens at rest
    MP_TOKEN_ENCRYPTION_KEY: str = ""

    # Mercado Pago SaaS app credentials
    MP_CLIENT_ID: str = ""
    MP_CLIENT_SECRET: str = ""
    MP_REDIRECT_URI: str = "http://localhost:8000/api/v1/payments/mp/oauth/callback"
    MP_WEBHOOK_SECRET: str = ""

    # OAuth Consumidor (Google / Apple)
    GOOGLE_OAUTH_CLIENT_ID: str = ""
    APPLE_OAUTH_CLIENT_ID: str = ""

    # Google Maps Platform (se usa primero hasta el límite gratuito; luego fallback automático)
    GOOGLE_MAPS_API_KEY: str = ""
    GOOGLE_MAPS_MONTHLY_LIMIT: int = 9500
    GOOGLE_MAPS_DAILY_LIMIT: int = 350
    GEOCODING_CACHE_TTL_DAYS: int = 30

    # SMTP para envío de códigos de verificación por correo (opcional en desarrollo)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "no-reply@dondecompro.app"

    # Seed defaults (dev only)
    SEED_ADMIN_EMAIL: str = "admin@dondecompro.app"
    SEED_ADMIN_PASSWORD: str = "Admin1234!"

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        """Impide arrancar en producción con secretos por defecto o DEBUG activo."""
        if self.ENVIRONMENT != "production":
            return self
        if self.DEBUG:
            raise ValueError("DEBUG debe ser False en entorno production.")
        if (
            not self.JWT_SECRET_KEY
            or self.JWT_SECRET_KEY.startswith("CHANGE_ME")
            or len(self.JWT_SECRET_KEY) < 32
        ):
            raise ValueError(
                "JWT_SECRET_KEY insegura: configurá una clave aleatoria de al menos 32 caracteres."
            )
        if (
            not self.MP_TOKEN_ENCRYPTION_KEY
            or self.MP_TOKEN_ENCRYPTION_KEY == _DEV_FERNET_PLACEHOLDER
        ):
            raise ValueError(
                "MP_TOKEN_ENCRYPTION_KEY debe configurarse con una clave Fernet "
                "propia en producción."
            )
        if not self.MP_WEBHOOK_SECRET:
            raise ValueError("MP_WEBHOOK_SECRET es obligatorio en producción.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
