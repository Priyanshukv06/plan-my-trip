"""Turns a provider connection string (e.g. Neon's) into SQLAlchemy async engine settings.

Neon gives `postgresql://user:pass@host/db?sslmode=require&channel_binding=require`. The asyncpg
driver rejects libpq-style `sslmode` / `channel_binding` query parameters, so they are removed
from the URL and expressed as driver arguments instead.
"""

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from sqlalchemy.engine import URL, make_url

_LIBPQ_ONLY_PARAMS = ("sslmode", "channel_binding", "sslrootcert", "options")
_SSL_REQUIRED = {"require", "verify-ca", "verify-full"}


@dataclass(frozen=True)
class EngineSettings:
    url: URL
    connect_args: dict[str, Any] = field(default_factory=dict)

    @property
    def is_postgres(self) -> bool:
        return self.url.get_backend_name() == "postgresql"


def engine_settings(raw_url: str) -> EngineSettings:
    url = make_url(raw_url)
    backend = url.get_backend_name()

    if backend == "sqlite":  # used by tests
        return EngineSettings(url.set(drivername="sqlite+aiosqlite"))
    if backend != "postgresql":
        raise ValueError(f"unsupported database backend: {backend}")

    sslmode = url.query.get("sslmode")
    query = {k: v for k, v in url.query.items() if k not in _LIBPQ_ONLY_PARAMS}
    url = url.set(drivername="postgresql+asyncpg", query=query)

    connect_args: dict[str, Any] = {
        # asyncpg waits forever by default. A connection silently dropped by the network or by
        # Neon's idle timeout would then hang a request indefinitely, so bound both phases.
        "timeout": 15,  # seconds to establish a connection (Neon cold start is ~1-5 s)
        "command_timeout": 20,  # seconds per query
        # Neon's "-pooler" endpoint is PgBouncer in transaction mode: a connection can be a
        # different server connection on every transaction, so asyncpg's prepared-statement
        # cache must be off and statement names must be unique.
        "statement_cache_size": 0,
        "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
    }
    if sslmode in _SSL_REQUIRED:
        connect_args["ssl"] = "require" if sslmode == "require" else "verify-full"
    return EngineSettings(url, connect_args)
