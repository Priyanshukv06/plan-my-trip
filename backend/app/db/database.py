import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db.url import engine_settings


class Database:
    """Owns the engine (connection pool) and hands out sessions. One per process."""

    def __init__(self, raw_url: str, *, schema: str | None = None) -> None:
        settings = engine_settings(raw_url)
        if settings.is_postgres:
            self.engine = create_async_engine(
                settings.url,
                connect_args=settings.connect_args,
                # Neon scales to zero and closes idle connections; check before use and
                # recycle well before its idle timeout so requests never get a dead one.
                pool_pre_ping=True,
                pool_recycle=240,
                pool_size=5,
                max_overflow=5,
            )
        else:  # SQLite (tests): one shared in-memory connection
            self.engine = create_async_engine(
                settings.url, poolclass=StaticPool, connect_args={"check_same_thread": False}
            )
        self._sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        if schema:
            self.engine.update_execution_options(schema_translate_map={None: schema})
        # Background log writes take turns, so a burst of requests can't use up the pool
        # that user-facing queries (saving/loading trips) need.
        self.background_lock = asyncio.Lock()

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self._sessions() as session:
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()
