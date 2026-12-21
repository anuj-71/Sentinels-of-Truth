from __future__ import annotations

import os
import secrets
import uuid
from typing import Any, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from backend.database.connection import check_database
from backend.database.repository import GroundTruthRepository
from backend.graph.state import create_initial_state
from backend.graph.workflow import compiled_graph
from backend.llm.client import llm_diagnostics

router = APIRouter(prefix="/api", tags=["Verification & Knowledge Management"])
repo = GroundTruthRepository()


reviewer_auth = HTTPBearer(auto_error=False)


def require_reviewer(
    credentials: HTTPAuthorizationCredentials | None = Depends(reviewer_auth),
    x_reviewer_token: str | None = Header(default=None),
) -> None:
    expected = os.environ.get("SENTINELS_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Reviewer access is disabled.")
    supplied = x_reviewer_token or (credentials.credentials if credentials else "")
    if not supplied or not secrets.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Reviewer authorization required.", headers={"WWW-Authenticate": "Bearer"})


class VerifyRequest(BaseModel):
    claim: str = Field(..., max_length=4000, description="The unverified claim string to investigate")
    archive: bool = False


class VerifyResponse(BaseModel):
    claim_id: str
    claim: str
    subject: str | None
    assessment: str | None
    decision: str | None
    decision_reason: str | None
    confidence: float
    verification_report: str | None
    missing_information: list[str]
    search_results: list[dict[str, Any]]
    evidence_reused: bool = False
    database_matches: list[dict[str, Any]]
    contradictions: list[dict[str, Any]]
    history: list[dict[str, Any]]


class GroundTruthItem(BaseModel):
    id: int
    claim_id: str
    subject: str
    claim: str
    verification_status: str
    confidence: float | None = 1.0
    evidence: str | None
    created_at: str | None = None
    updated_at: str | None = None


class FlaggedClaimItem(BaseModel):
    id: int
    claim_id: str
    subject: str
    claim: str
    alpha_assessment: str
    alpha_report: str | None = None
    contradicting_ground_truth_id: int | None = None
    contradicting_ground_truth_claim: str | None = None
    status: str
    reviewer_notes: str | None = None
    created_at: str | None = None
    resolved_at: str | None = None


class ResolveFlaggedRequest(BaseModel):
    action: str = Field(
        ...,
        description="Resolution action: OVERWRITE_GROUND_TRUTH, KEEP_ORIGINAL, or DISCARD",
    )
    notes: Optional[str] = Field(None, description="Human reviewer justification notes")


@router.get("/health")
def health_check() -> dict[str, str]:
    try:
        check_database()
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable.") from None
    return {"status": "ok", "database": "available"}


@router.get("/diagnostics", dependencies=[Depends(require_reviewer)])
def get_diagnostics() -> dict[str, Any]:
    return llm_diagnostics.get_summary()


@router.post("/verify", response_model=VerifyResponse)
def verify_claim(
    request: VerifyRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(reviewer_auth),
    x_reviewer_token: str | None = Header(default=None),
) -> dict[str, Any]:
    if request.archive:
        require_reviewer(credentials, x_reviewer_token)
    cleaned_claim = request.claim.strip()
    if not cleaned_claim:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Claim cannot be empty or whitespace.",
        )

    initial_state = create_initial_state(cleaned_claim, str(uuid.uuid4()))
    initial_state["persist"] = request.archive
    initial_state["reuse_evidence"] = not request.archive
    try:
        final_state = compiled_graph.invoke(initial_state)
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Evidence database unavailable. Try again shortly.") from None
    except (ValueError, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Claim verification could not complete. Check the configured evidence providers and retry.",
        )

    return final_state


@router.get("/ground-truth", dependencies=[Depends(require_reviewer)], response_model=list[GroundTruthItem])
def get_ground_truth() -> list[dict[str, Any]]:
    records = repo.get_all()
    return [
        {
            "id": r.id,
            "claim_id": r.claim_id,
            "subject": r.subject,
            "claim": r.claim,
            "verification_status": r.verification_status,
            "confidence": r.confidence,
            "evidence": r.evidence,
            "created_at": r.created_at.isoformat() if hasattr(r, "created_at") and r.created_at else "",
            "updated_at": r.updated_at.isoformat() if hasattr(r, "updated_at") and r.updated_at else "",
        }
        for r in records
    ]


@router.get("/flagged", dependencies=[Depends(require_reviewer)], response_model=list[FlaggedClaimItem])
def get_flagged_claims() -> list[dict[str, Any]]:
    """Retrieve all claims queued for human review due to contradiction with Ground Truth."""
    records = repo.get_all_flagged()
    return [
        {
            "id": r.id,
            "claim_id": r.claim_id,
            "subject": r.subject,
            "claim": r.claim,
            "alpha_assessment": r.alpha_assessment,
            "alpha_report": r.alpha_report,
            "contradicting_ground_truth_id": r.contradicting_ground_truth_id,
            "contradicting_ground_truth_claim": r.contradicting_ground_truth_claim,
            "status": r.status,
            "reviewer_notes": r.reviewer_notes,
            "created_at": r.created_at.isoformat() if hasattr(r, "created_at") and r.created_at else "",
            "resolved_at": r.resolved_at.isoformat() if hasattr(r, "resolved_at") and r.resolved_at else "",
        }
        for r in records
    ]


@router.post("/flagged/{flag_id}/resolve", dependencies=[Depends(require_reviewer)], response_model=FlaggedClaimItem)
def resolve_flagged_claim(flag_id: int, request: ResolveFlaggedRequest) -> dict[str, Any]:
    """Resolve a flagged contradiction conflict with human editor override."""
    valid_actions = {"OVERWRITE_GROUND_TRUTH", "KEEP_ORIGINAL", "DISCARD"}
    if request.action not in valid_actions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid action '{request.action}'. Valid options: {sorted(valid_actions)}",
        )

    try:
        resolved = repo.resolve_flagged_claim(flag_id, request.action, request.notes)
    except ValueError as err:
        raise HTTPException(status_code=409, detail=str(err)) from err
    if not resolved:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flagged claim ID {flag_id} not found.",
        )

    return {
        "id": resolved.id,
        "claim_id": resolved.claim_id,
        "subject": resolved.subject,
        "claim": resolved.claim,
        "alpha_assessment": resolved.alpha_assessment,
        "alpha_report": resolved.alpha_report,
        "contradicting_ground_truth_id": resolved.contradicting_ground_truth_id,
        "contradicting_ground_truth_claim": resolved.contradicting_ground_truth_claim,
        "status": resolved.status,
        "reviewer_notes": resolved.reviewer_notes,
        "created_at": resolved.created_at.isoformat() if hasattr(resolved, "created_at") and resolved.created_at else "",
        "resolved_at": resolved.resolved_at.isoformat() if hasattr(resolved, "resolved_at") and resolved.resolved_at else "",
    }
