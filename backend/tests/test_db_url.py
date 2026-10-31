import pytest

from app.db.url import engine_settings

NEON = "postgresql://user:p%40ss@ep-x-pooler.c-4.ap-southeast-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"


def test_neon_url_becomes_asyncpg_with_ssl_and_no_libpq_params() -> None:
    settings = engine_settings(NEON)
    assert settings.url.drivername == "postgresql+asyncpg"
    assert dict(settings.url.query) == {}
    assert settings.url.password == "p@ss"
    assert settings.connect_args["ssl"] == "require"
    # PgBouncer (transaction mode) safety
    assert settings.connect_args["statement_cache_size"] == 0
    # Never wait forever on a dead connection.
    assert settings.connect_args["timeout"] > 0 and settings.connect_args["command_timeout"] > 0
    name_func = settings.connect_args["prepared_statement_name_func"]
    assert name_func() != name_func()


def test_other_query_params_are_kept() -> None:
    url = engine_settings("postgresql://u:p@h/db?sslmode=disable&application_name=trips").url
    assert dict(url.query) == {"application_name": "trips"}


def test_sqlite_for_tests() -> None:
    assert engine_settings("sqlite://").url.drivername == "sqlite+aiosqlite"


def test_unsupported_backend() -> None:
    with pytest.raises(ValueError):
        engine_settings("mysql://u:p@h/db")
