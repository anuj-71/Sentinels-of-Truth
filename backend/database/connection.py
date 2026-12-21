from __future__ import annotations

import os
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database.models import Base

DEFAULT_DATABASE_URL = "sqlite:///./ground_truth.db"

_engine = None
_session_factory = None


def get_database_url() -> str:
    return normalize_database_url(os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL))


def normalize_database_url(url: str) -> str:
    if url.startswith(("postgres://", "postgresql://")):
        return "postgresql+psycopg://" + url.split("://", 1)[1]
    return url


def get_engine(db_url: str | None = None):
    global _engine
    url = normalize_database_url(db_url) if db_url else get_database_url()
    if _engine is not None and (db_url is None or str(_engine.url) == url):
        return _engine

    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    if url in ("sqlite://", "sqlite:///:memory:"):
        eng = create_engine(url, connect_args=connect_args, poolclass=StaticPool)
    else:
        eng = create_engine(url, connect_args=connect_args)

    if eng.dialect.name == "sqlite":
        @event.listens_for(eng, "connect")
        def configure_sqlite(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=5000")

    if db_url is None:
        _engine = eng
    return eng


def init_db(engine=None) -> None:
    eng = engine or get_engine()
    Base.metadata.create_all(bind=eng)

    # SQLite lightweight column migration for existing database files
    if eng.dialect.name == "sqlite" and eng.url.database not in (None, "", ":memory:"):
        with eng.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            columns = {row[1] for row in conn.execute(text("PRAGMA table_info(ground_truth)"))}
            if "confidence" not in columns:
                conn.execute(text("ALTER TABLE ground_truth ADD COLUMN confidence FLOAT"))
            if "updated_at" not in columns:
                conn.execute(text("ALTER TABLE ground_truth ADD COLUMN updated_at DATETIME"))


def get_session_factory(engine=None) -> sessionmaker[Session]:
    global _session_factory
    eng = engine or get_engine()
    if _session_factory is not None and engine is None:
        return _session_factory

    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    if engine is None:
        _session_factory = sf
    return sf
