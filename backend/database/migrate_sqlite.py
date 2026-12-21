"""Check or copy a verified SQLite backup into an empty PostgreSQL database."""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

from sqlalchemy import DateTime, create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from backend.database.connection import normalize_database_url
from backend.database.models import Base, FlaggedClaim, GroundTruth

TABLES = (GroundTruth.__table__, FlaggedClaim.__table__)


class MigrationError(Exception):
    pass


def read_backup(path: Path) -> dict[str, list[dict]]:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
        source.row_factory = sqlite3.Row
        if [tuple(row) for row in source.execute("PRAGMA integrity_check")] != [("ok",)]:
            raise MigrationError("SQLite backup failed its integrity check.")

        archive = {}
        for table in TABLES:
            records = []
            for row in source.execute(f"SELECT * FROM {table.name} ORDER BY id"):
                record = dict(row)
                if table is GroundTruth.__table__:
                    record.setdefault("confidence", 1.0)
                    record["updated_at"] = record.get("updated_at") or record["created_at"]
                for column in table.columns:
                    if isinstance(column.type, DateTime) and record[column.name] is not None:
                        record[column.name] = datetime.fromisoformat(record[column.name])
                records.append(record)
            archive[table.name] = records
    return archive


def copy_to_postgres(archive: dict[str, list[dict]], url: str) -> None:
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            Base.metadata.create_all(connection)
            for table in TABLES:
                connection.exec_driver_sql(f"LOCK TABLE {table.name} IN ACCESS EXCLUSIVE MODE")
                if connection.scalar(select(func.count()).select_from(table)):
                    raise MigrationError("Destination archive is not empty. Export it before planning a merge.")

            for table in TABLES:
                records = archive[table.name]
                if records:
                    connection.execute(table.insert(), records)
                    connection.execute(
                        text("SELECT setval(pg_get_serial_sequence(:name, 'id'), :last_id)"),
                        {"name": table.name, "last_id": records[-1]["id"]},
                    )
                imported = connection.execute(select(table).order_by(table.c.id)).mappings().all()
                if imported != records:
                    raise MigrationError(f"Readback verification failed for {table.name}.")
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--apply", action="store_true", help="Copy into PostgreSQL using DATABASE_URL.")
    args = parser.parse_args()
    try:
        archive = read_backup(args.backup)
        if args.apply:
            url = normalize_database_url(os.environ.get("DATABASE_URL", ""))
            if not url or make_url(url).get_backend_name() != "postgresql":
                raise MigrationError("Set DATABASE_URL to the empty destination PostgreSQL database.")
            copy_to_postgres(archive, url)
    except (sqlite3.Error, SQLAlchemyError, KeyError, ValueError, OSError):
        print("Database operation failed. Check the backup schema and database settings.", file=sys.stderr)
        return 1
    except MigrationError as error:
        print(str(error), file=sys.stderr)
        return 1
    for name, records in archive.items():
        print(f"{name}: {len(records)} rows {'copied and verified' if args.apply else 'in verified backup'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
