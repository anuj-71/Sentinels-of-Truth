from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend.database.connection import get_session_factory
from backend.database.models import SearchEvidence

EVIDENCE_TTL = timedelta(hours=24)


def _claim_key(claim: str) -> str:
    return sha256(" ".join(claim.split()).encode()).hexdigest()


def find_evidence(claim: str) -> list[dict]:
    with get_session_factory()() as session:
        return session.scalar(
            select(SearchEvidence.sources).where(
                SearchEvidence.claim_key == _claim_key(claim),
                SearchEvidence.expires_at > datetime.now(timezone.utc),
            )
        ) or []


def save_evidence(claim: str, sources: list[dict]) -> None:
    now = datetime.now(timezone.utc)
    with get_session_factory().begin() as session:
        insert = postgres_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
        statement = insert(SearchEvidence).values(
            claim_key=_claim_key(claim),
            sources=sources,
            expires_at=now + EVIDENCE_TTL,
        )
        session.execute(delete(SearchEvidence).where(SearchEvidence.expires_at <= now))
        session.execute(
            statement.on_conflict_do_update(
                index_elements=[SearchEvidence.claim_key],
                set_={"sources": statement.excluded.sources, "expires_at": statement.excluded.expires_at},
                where=statement.excluded.expires_at >= SearchEvidence.expires_at,
            )
        )
