import asyncio
import contextlib
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.models_registry  # noqa: F401
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.modules.memberships.service import expire_overdue_memberships


async def _membership_expiration_loop() -> None:
    """Tarea periódica (cada 6 horas) que vence membresías expiradas automáticamente."""
    await asyncio.sleep(10)
    while True:
        try:
            async with AsyncSessionLocal() as db:
                await expire_overdue_memberships(db)
        except Exception:
            pass
        await asyncio.sleep(6 * 3600)


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(_membership_expiration_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        debug=settings.DEBUG,
        lifespan=lifespan,
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json"
        if settings.ENVIRONMENT != "production"
        else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Merchant-ID",
            "X-Requested-With",
            "Accept",
        ],
    )

    @app.middleware("http")
    async def add_security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=(self)"
        )
        if settings.ENVIRONMENT == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    uploads_dir = Path("uploads")
    uploads_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")

    @app.get("/health", tags=["Health"])
    async def healthcheck(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
        postgis_version = (await db.execute(text("SELECT PostGIS_Version()"))).scalar_one()
        return {
            "status": "ok",
            "environment": settings.ENVIRONMENT,
            "postgis": str(postgis_version),
        }

    return app


app = create_app()
