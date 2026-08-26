from __future__ import annotations

import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database.models import Base

DEFAULT_DATABASE_URL = "sqlite:///./ground_truth.db"

_engine = None
_session_factory = None


def get_database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def get_engine(db_url: str | None = None):
    global _engine
    url = db_url or get_database_url()
    if _engine is not None and (db_url is None or str(_engine.url) == url):
        return _engine

    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    if url in ("sqlite://", "sqlite:///:memory:"):
        eng = create_engine(url, connect_args=connect_args, poolclass=StaticPool)
    else:
        eng = create_engine(url, connect_args=connect_args)

    if db_url is None:
        _engine = eng
    return eng


def init_db(engine=None) -> None:
    eng = engine or get_engine()
    Base.metadata.create_all(bind=eng)

    # SQLite lightweight column migration for existing database files
    url = str(eng.url)
    if "sqlite" in url and ":memory:" not in url:
        with eng.connect() as conn:
            try:
                result = conn.execute(text("PRAGMA table_info(ground_truth)")).fetchall()
                col_names = {row[1] for row in result}
                if "confidence" not in col_names:
                    conn.execute(text("ALTER TABLE ground_truth ADD COLUMN confidence FLOAT"))
                if "updated_at" not in col_names:
                    conn.execute(text("ALTER TABLE ground_truth ADD COLUMN updated_at DATETIME"))
                conn.commit()
            except Exception:
                pass


def get_session_factory(engine=None) -> sessionmaker[Session]:
    global _session_factory
    eng = engine or get_engine()
    if _session_factory is not None and engine is None:
        return _session_factory

    sf = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    if engine is None:
        _session_factory = sf
    return sf
