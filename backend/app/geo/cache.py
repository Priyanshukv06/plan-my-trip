"""Caches geocoding results (hits AND misses) in memory and in Postgres.

Each place is looked up at most once ever: repeat trips, refinements and other users' plans for
the same city are answered from the cache, which keeps us far inside Nominatim's usage policy.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.db.database import Database
from app.db.models import GeocodeCacheEntry
from app.geo.base import GeoArea, Geocoder, GeoPoint

logger = logging.getLogger(__name__)

MISS = "miss"  # memory marker for "looked up, nothing found"


def cache_key(query: str, within: GeoArea | None) -> str:
    normalized = " ".join(query.lower().split())
    return f"{normalized}|{within.cache_key() if within else '*'}"[:500]


class CachedGeocoder:
    async def aclose(self) -> None:
        close = getattr(self._inner, "aclose", None)
        if close is not None:
            await close()

    def __init__(self, inner: Geocoder, db: Database | None) -> None:
        self._inner = inner
        self._db = db
        self._memory: dict[str, GeoArea | str] = {}
        self.name = inner.name
        self.lookups = 0  # upstream calls made (for logs/tests)

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        key = cache_key(query, within)
        if key in self._memory:
            cached = self._memory[key]
            return None if cached == MISS else cached  # type: ignore[return-value]

        stored = await self._read(key)
        if stored is not None:
            self._memory[key] = stored
            return None if stored == MISS else stored  # type: ignore[return-value]

        # GeocodeError propagates and is NOT cached: a failure may be temporary.
        self.lookups += 1
        result = await self._inner.search(query, within=within)
        self._memory[key] = result or MISS
        await self._write(key, result)
        return result

    async def prefetch(self, queries: list[tuple[str, GeoArea | None]]) -> None:
        """Load many cached results in ONE database query (instead of one round trip each)."""
        keys = {cache_key(q, within) for q, within in queries} - self._memory.keys()
        if self._db is None or not keys:
            return
        try:
            async with self._db.session() as session:
                rows = await session.scalars(
                    select(GeocodeCacheEntry).where(GeocodeCacheEntry.query_key.in_(keys))
                )
                for row in rows:
                    self._memory[row.query_key] = self._from_row(row)
        except Exception:
            logger.warning("geocode cache prefetch failed", exc_info=True)

    @staticmethod
    def _from_row(row: GeocodeCacheEntry) -> GeoArea | str:
        if not row.found or row.lat is None or row.lng is None:
            return MISS

        def edge(value: float | None, fallback: float) -> float:
            return fallback if value is None else value  # 0.0 is a real coordinate

        return GeoArea(
            center=GeoPoint(row.lat, row.lng),
            south=edge(row.south, row.lat),
            west=edge(row.west, row.lng),
            north=edge(row.north, row.lat),
            east=edge(row.east, row.lng),
        )

    async def _read(self, key: str) -> GeoArea | str | None:
        if self._db is None:
            return None
        try:
            async with self._db.session() as session:
                row = await session.scalar(
                    select(GeocodeCacheEntry).where(GeocodeCacheEntry.query_key == key)
                )
        except Exception:
            logger.warning("geocode cache read failed", exc_info=True)
            return None
        return None if row is None else self._from_row(row)

    async def _write(self, key: str, result: GeoArea | None) -> None:
        if self._db is None:
            return
        values = {
            "query_key": key,
            "provider": self._inner.name,
            "found": result is not None,
            "lat": result.center.lat if result else None,
            "lng": result.center.lng if result else None,
            "south": result.south if result else None,
            "west": result.west if result else None,
            "north": result.north if result else None,
            "east": result.east if result else None,
            "created_at": datetime.now(UTC),
        }
        insert = pg_insert if self._db.engine.dialect.name == "postgresql" else sqlite_insert
        statement = insert(GeocodeCacheEntry).values(**values).on_conflict_do_nothing()
        try:
            async with self._db.session() as session:
                await session.execute(statement)
                await session.commit()
        except Exception:
            logger.warning("geocode cache write failed", exc_info=True)
