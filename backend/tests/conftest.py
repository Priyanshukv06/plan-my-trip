from collections.abc import AsyncIterator

import pytest

from app.db.database import Database
from app.db.models import Base


@pytest.fixture
async def db() -> AsyncIterator[Database]:
    """A fresh in-memory SQLite database with all tables (same models as Postgres)."""
    database = Database("sqlite://")
    async with database.engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield database
    await database.dispose()
