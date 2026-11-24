"""Uses a unique, disposable schema; never migrates or modifies existing app tables.

CI supplies TEST_DATABASE_URL. Locally, TEST_USE_CONFIGURED_DB=1 explicitly opts into
the configured Postgres server, but still only creates/drops generated test schemas.
"""

import asyncio
import os
import re
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from app.config import Settings
from app.db.database import Database
from app.db.models import Trip
from app.db.repository import get_trip_by_slug, save_trip
from app.limits import RateLimitExceededError
from app.llm.prompts import Prompt
from app.schemas.itinerary import parse_llm_itinerary
from app.services.usage import Capacity
from scripts.backup_db import export_snapshot, restore_snapshot
from tests.factories import itinerary_json

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL") and os.environ.get("TEST_USE_CONFIGURED_DB") != "1",
    reason="Postgres integration requires an explicit test connection",
)


@pytest.fixture
async def postgres_factory():
    raw = os.environ.get("TEST_DATABASE_URL")
    if not raw:
        raw = Settings().database_url.get_secret_value()
    databases = []

    async def create():
        schema = "tp_test_" + uuid4().hex
        assert re.fullmatch(r"tp_test_[a-f0-9]{32}", schema)
        db = Database(raw, schema=schema)
        databases.append((db, schema))
        async with db.engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            await connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))

            def migrate(sync_connection):
                config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
                config.attributes.update(connection=sync_connection, schema=schema)
                command.upgrade(config, "head")

            await connection.run_sync(migrate)
        return db

    try:
        yield create
    finally:
        for db, schema in databases:
            # Only these freshly generated test schemas are eligible for cleanup.
            assert re.fullmatch(r"tp_test_[a-f0-9]{32}", schema)
            async with db.engine.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
            await db.dispose()


async def test_postgres_atomic_reservations_across_instances(postgres_factory):
    db = await postgres_factory()
    settings = Settings(_env_file=None, llm_daily_cap=5)
    capacities = [Capacity(settings) for _ in range(20)]
    results = await asyncio.gather(
        *(c.reserve(db, Prompt("s", "u")) for c in capacities), return_exceptions=True
    )
    assert sum(r is None for r in results) == 5
    assert sum(isinstance(r, RateLimitExceededError) for r in results) == 15


async def test_postgres_migration_idempotency_and_backup_restore(postgres_factory, tmp_path):
    source, target = await postgres_factory(), await postgres_factory()
    itinerary = parse_llm_itinerary(itinerary_json())
    trips = await asyncio.gather(
        *(
            save_trip(source, itinerary, None, management_token="a" * 32, idempotency_key="b" * 32)
            for _ in range(10)
        )
    )
    assert len({t.id for t in trips}) == 1
    path = tmp_path / "snapshot.jsonl"
    await export_snapshot(source, path)
    # A truncated backup may contain valid rows; the entire restore must roll back.
    broken = tmp_path / "truncated.jsonl"
    broken.write_text(
        "\n".join(path.read_text(encoding="utf-8").splitlines()[:-1]) + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="incomplete"):
        await restore_snapshot(target, broken)
    async with target.session() as session:
        assert not list(await session.scalars(select(Trip)))
    await restore_snapshot(target, path)
    restored = await get_trip_by_slug(target, trips[0].share_slug)
    assert restored.itinerary == itinerary.model_dump(mode="json")
    assert restored.management_hash == trips[0].management_hash
    with pytest.raises(ValueError, match="empty"):
        await restore_snapshot(target, path)
    async with target.session() as session:
        assert len(list(await session.scalars(select(Trip)))) == 1
