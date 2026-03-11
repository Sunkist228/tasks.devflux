"""Async database engine & session helpers."""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.models import Base

logger = logging.getLogger(__name__)

# Ensure SQLite directory exists
_url = settings.database_url
if _url.startswith("sqlite"):
    _db_path = _url.split("///", 1)[-1]
    Path(_db_path).parent.mkdir(parents=True, exist_ok=True)

engine = create_async_engine(_url, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    """Create all tables if they don't exist."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database initialized: %s", _url)


async def get_session() -> AsyncSession:
    """Return a new async session (caller must close)."""
    return async_session()
