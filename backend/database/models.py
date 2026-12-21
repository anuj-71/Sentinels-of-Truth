from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import JSON, Column, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class SearchEvidence(Base):
    __tablename__ = "search_evidence"

    claim_key = Column(String(64), primary_key=True)
    sources = Column(JSON, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


class GroundTruth(Base):
    __tablename__ = "ground_truth"

    id = Column(Integer, primary_key=True, autoincrement=True)
    claim_id = Column(String(64), unique=True, nullable=False, index=True)
    subject = Column(String(255), nullable=False, index=True)
    claim = Column(Text, nullable=False)
    verification_status = Column(String(32), nullable=False)
    confidence = Column(Float, nullable=True, default=1.0)
    evidence = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)


class FlaggedClaim(Base):
    """Stores claims flagged for human review due to contradiction with Ground Truth."""
    __tablename__ = "flagged_claims"

    id = Column(Integer, primary_key=True, autoincrement=True)
    claim_id = Column(String(64), unique=True, nullable=False, index=True)
    subject = Column(String(255), nullable=False, index=True)
    claim = Column(Text, nullable=False)
    alpha_assessment = Column(String(32), nullable=False)
    alpha_report = Column(Text, nullable=True)
    contradicting_ground_truth_id = Column(Integer, nullable=True)
    contradicting_ground_truth_claim = Column(Text, nullable=True)
    status = Column(String(32), default="PENDING_REVIEW", nullable=False)  # PENDING_REVIEW, RESOLVED_OVERWRITE, RESOLVED_KEEP_ORIGINAL, RESOLVED_DISCARD
    reviewer_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    resolved_at = Column(DateTime, nullable=True)
