from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional, TypedDict


class HistoryEntry(TypedDict):
    agent: str
    action: str
    detail: str
    timestamp: str


class InvestigationState(TypedDict):
    claim_id: str
    claim: str
    persist: bool
    reuse_evidence: bool
    evidence_reused: bool
    subject: Optional[str]
    assessment: Optional[str]
    missing_information: list[str]
    search_results: list[dict]
    verification_report: Optional[str]
    confidence: float
    decision: Optional[str]
    decision_reason: Optional[str]
    database_matches: list[dict]
    contradictions: list[dict]
    history: list[HistoryEntry]


def create_initial_state(claim: str, claim_id: Optional[str] = None) -> InvestigationState:
    return {
        "claim_id": claim_id or str(uuid.uuid4()),
        "claim": claim,
        "persist": True,
        "reuse_evidence": False,
        "evidence_reused": False,
        "subject": None,
        "assessment": None,
        "missing_information": [],
        "search_results": [],
        "verification_report": None,
        "confidence": 0.0,
        "decision": None,
        "decision_reason": None,
        "database_matches": [],
        "contradictions": [],
        "history": [],
    }
