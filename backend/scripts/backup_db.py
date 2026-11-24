"""Application-data backup/restore for this small deployment.

python -m scripts.backup_db export path.jsonl
python -m scripts.backup_db restore path.jsonl --empty-target

Restore requires a separately configured, migrated, EMPTY database. It never drops data.
Treat backups as private: they contain itinerary data and token hashes.
"""

import argparse
import asyncio
import hashlib
import json
from datetime import date, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import Date, DateTime, Uuid, func, select

from app.config import get_settings
from app.db.database import Database
from app.db.models import Base


def encode(value):
    if isinstance(value, datetime | date | UUID):
        return str(value)
    raise TypeError(type(value).__name__)


async def export_snapshot(db: Database, path: Path):
    digest = hashlib.sha256()
    # Exclusive creation avoids accidentally overwriting the last good backup.
    with path.open("x", encoding="utf-8", newline="\n") as output:

        def write(value):
            line = json.dumps(value, default=encode, sort_keys=True) + "\n"
            output.write(line)
            digest.update(line.encode())

        write({"format": 1, "schema_revision": "0003"})
        async with db.engine.connect() as connection:
            if db.engine.dialect.name == "postgresql":
                connection = await connection.execution_options(isolation_level="REPEATABLE READ")
            async with connection.begin():
                for table in Base.metadata.sorted_tables:
                    async with connection.stream(select(table)) as rows:
                        async for row in rows.mappings():
                            write({"table": table.name, "row": dict(row)})
        output.write(json.dumps({"sha256": digest.hexdigest()}) + "\n")


async def restore_snapshot(db: Database, path: Path):
    digest = hashlib.sha256()
    with path.open(encoding="utf-8") as source:
        first = source.readline()
        if json.loads(first) != {"format": 1, "schema_revision": "0003"}:
            raise ValueError("unsupported backup format or schema revision")
        digest.update(first.encode())
        async with db.engine.begin() as connection:
            for table in Base.metadata.sorted_tables:
                if await connection.scalar(select(func.count()).select_from(table)):
                    raise ValueError("restore target must be empty")
            verified = False
            for line in source:
                item = json.loads(line)
                if "sha256" in item:
                    if item["sha256"] != digest.hexdigest() or source.read().strip():
                        raise ValueError("backup checksum mismatch")
                    verified = True
                    break
                digest.update(line.encode())
                table = Base.metadata.tables[item["table"]]
                values = item["row"]
                for column in table.columns:
                    value = values.get(column.name)
                    if value is None:
                        continue
                    if isinstance(column.type, DateTime):
                        values[column.name] = datetime.fromisoformat(value)
                    elif isinstance(column.type, Date):
                        values[column.name] = date.fromisoformat(value)
                    elif isinstance(column.type, Uuid):
                        values[column.name] = UUID(value)
                await connection.execute(table.insert().values(**values))
            if not verified:
                raise ValueError("incomplete backup")


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["export", "restore"])
    parser.add_argument("path", type=Path)
    parser.add_argument("--empty-target", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    if not settings.database_url:
        parser.error("DATABASE_URL is required")
    if args.operation == "restore" and not args.empty_target:
        parser.error("restore requires --empty-target and a separately configured empty database")
    db = Database(settings.database_url.get_secret_value())
    try:
        await (export_snapshot if args.operation == "export" else restore_snapshot)(db, args.path)
        print("Completed", args.operation)
    finally:
        await db.dispose()


if __name__ == "__main__":
    asyncio.run(main())
