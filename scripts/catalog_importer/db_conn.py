"""Utilidad de conexión PostgreSQL async para los scripts de ingesta (host o Docker)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

ROOT_DIR = Path(__file__).resolve().parents[2]


def resolve_database_url() -> str:
    """Resuelve la URL asyncpg leyendo `.env` y adaptando host/puerto si corre fuera de Docker."""
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        load_dotenv(env_file)

    explicit = os.getenv("IMPORTER_DATABASE_URL")
    if explicit:
        return explicit

    in_docker = Path("/.dockerenv").exists()
    user = os.getenv("POSTGRES_USER", "dondecompro")
    password = os.getenv("POSTGRES_PASSWORD", "dondecompro_dev_pass")
    db_name = os.getenv("POSTGRES_DB", "dondecompro")

    if in_docker:
        host = os.getenv("POSTGRES_HOST", "db")
        port = "5432"
    else:
        host = "127.0.0.1"
        port = os.getenv("POSTGRES_PORT", "5432")

    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{db_name}"


def create_importer_session_factory() -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(resolve_database_url(), pool_pre_ping=True)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    return engine, factory
