"""The migration must create exactly what the models describe (no drift between the two)."""

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from app.db.models import Base

BACKEND = Path(__file__).resolve().parents[1]


def test_migrations_match_models(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "migrated.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        config = Config(str(BACKEND / "alembic.ini"))
        command.upgrade(config, "head")
    finally:
        get_settings.cache_clear()

    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert diff == [], f"models and migrations differ: {diff}"
