from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from backend.database.connection import get_session_factory, init_db
from backend.database.models import FlaggedClaim, GroundTruth


class GroundTruthRepository:
    def __init__(self, session_factory=None) -> None:
        if session_factory is None:
            init_db()
            self._session_factory = get_session_factory()
        else:
            self._session_factory = session_factory

    def get_session(self) -> Session:
        return self._session_factory()

    def find_similar_claims(self, subject: str) -> list[GroundTruth]:
        with self.get_session() as session:
            clean_sub = subject.strip()
            return (
                session.query(GroundTruth)
                .filter(
                    or_(
                        GroundTruth.subject.ilike(f"%{clean_sub}%"),
                        GroundTruth.claim.ilike(f"%{clean_sub}%"),
                    )
                )
                .all()
            )

    def find_similar_claims_semantic(
        self, subject: str, claim: str, top_k: int = 5, min_score: float = 0.25
    ) -> list[GroundTruth]:
        """Finds existing ground truth claims using semantic similarity search.
        Uses sentence-transformers ('all-MiniLM-L6-v2') if available,
        with a lightweight token-vector cosine similarity fallback.
        """
        with self.get_session() as session:
            all_records = session.query(GroundTruth).all()
            if not all_records:
                return []

            query_text = f"{subject} {claim}".strip().lower()

            # Try sentence-transformers if installed
            try:
                from sentence_transformers import SentenceTransformer, util
                model = SentenceTransformer("all-MiniLM-L6-v2")
                record_texts = [f"{r.subject} {r.claim}".strip().lower() for r in all_records]
                query_emb = model.encode(query_text, convert_to_tensor=True)
                doc_embs = model.encode(record_texts, convert_to_tensor=True)
                scores = util.cos_sim(query_emb, doc_embs)[0].tolist()

                scored_records = [
                    (record, float(score))
                    for record, score in zip(all_records, scores)
                    if float(score) >= min_score
                ]
                scored_records.sort(key=lambda x: x[1], reverse=True)
                return [r for r, _ in scored_records[:top_k]]
            except Exception:
                pass

            # Fallback: lightweight token-vector / Jaccard similarity
            import re
            query_words = set(re.findall(r"\b\w+\b", query_text))
            if not query_words:
                return []

            scored_records = []
            for r in all_records:
                doc_words = set(re.findall(r"\b\w+\b", f"{r.subject} {r.claim}".lower()))
                if not doc_words:
                    continue
                intersection = query_words & doc_words
                union = query_words | doc_words
                jaccard = len(intersection) / len(union) if union else 0.0
                overlap = len(intersection) / len(query_words)
                score = (jaccard * 0.4) + (overlap * 0.6)
                if score >= min_score:
                    scored_records.append((r, score))

            scored_records.sort(key=lambda x: x[1], reverse=True)
            return [r for r, _ in scored_records[:top_k]]

    def insert_claim(
        self,
        claim_id: str,
        subject: str,
        claim: str,
        verification_status: str,
        evidence: Optional[str] = None,
        confidence: float = 1.0,
    ) -> GroundTruth:
        with self.get_session() as session:
            record = GroundTruth(
                claim_id=claim_id,
                subject=subject,
                claim=claim,
                verification_status=verification_status,
                evidence=evidence,
                confidence=confidence,
            )
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def insert_flagged_claim(
        self,
        claim_id: str,
        subject: str,
        claim: str,
        alpha_assessment: str,
        alpha_report: Optional[str] = None,
        contradicting_ground_truth_id: Optional[int] = None,
        contradicting_ground_truth_claim: Optional[str] = None,
    ) -> FlaggedClaim:
        with self.get_session() as session:
            # Check if already exists in flagged
            existing = session.query(FlaggedClaim).filter(FlaggedClaim.claim_id == claim_id).first()
            if existing:
                return existing

            record = FlaggedClaim(
                claim_id=claim_id,
                subject=subject,
                claim=claim,
                alpha_assessment=alpha_assessment,
                alpha_report=alpha_report,
                contradicting_ground_truth_id=contradicting_ground_truth_id,
                contradicting_ground_truth_claim=contradicting_ground_truth_claim,
                status="PENDING_REVIEW",
            )
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def get_all(self) -> list[GroundTruth]:
        with self.get_session() as session:
            return session.query(GroundTruth).order_by(GroundTruth.created_at.desc()).all()

    def get_by_claim_id(self, claim_id: str) -> Optional[GroundTruth]:
        with self.get_session() as session:
            return session.query(GroundTruth).filter(GroundTruth.claim_id == claim_id).first()

    def get_all_flagged(self) -> list[FlaggedClaim]:
        with self.get_session() as session:
            return session.query(FlaggedClaim).order_by(FlaggedClaim.created_at.desc()).all()

    def get_flagged_by_id(self, flag_id: int) -> Optional[FlaggedClaim]:
        with self.get_session() as session:
            return session.query(FlaggedClaim).filter(FlaggedClaim.id == flag_id).first()

    def resolve_flagged_claim(
        self, flag_id: int, action: str, reviewer_notes: Optional[str] = None
    ) -> Optional[FlaggedClaim]:
        """Resolves a flagged claim conflict.
        action can be:
        - 'OVERWRITE_GROUND_TRUTH': Replaces/updates the conflicting GT entry with the new claim.
        - 'KEEP_ORIGINAL': Retains original GT entry and marks flagged record as resolved.
        - 'DISCARD': Discards the flagged claim.
        """
        with self.get_session() as session:
            if session.get_bind().dialect.name == "sqlite":
                session.execute(text("BEGIN IMMEDIATE"))
            flagged = (
                session.query(FlaggedClaim)
                .filter(FlaggedClaim.id == flag_id)
                .with_for_update()
                .first()
            )
            if not flagged:
                return None
            if flagged.status != "PENDING_REVIEW":
                raise ValueError("This claim has already been resolved.")

            now = datetime.now(timezone.utc)
            flagged.reviewer_notes = reviewer_notes
            flagged.resolved_at = now

            if action == "OVERWRITE_GROUND_TRUTH":
                flagged.status = "RESOLVED_OVERWRITE"
                if flagged.contradicting_ground_truth_id:
                    gt = session.query(GroundTruth).filter(GroundTruth.id == flagged.contradicting_ground_truth_id).first()
                    if gt is None:
                        raise ValueError("The conflicting record no longer exists.")
                    gt.claim = flagged.claim
                    gt.subject = flagged.subject
                    gt.verification_status = flagged.alpha_assessment
                    gt.evidence = flagged.alpha_report
                    gt.confidence = None
                    gt.updated_at = now
                else:
                    # Insert as new ground truth
                    new_gt = GroundTruth(
                        claim_id=flagged.claim_id,
                        subject=flagged.subject,
                        claim=flagged.claim,
                        verification_status=flagged.alpha_assessment,
                        evidence=flagged.alpha_report,
                        created_at=now,
                    )
                    session.add(new_gt)
            elif action == "KEEP_ORIGINAL":
                flagged.status = "RESOLVED_KEEP_ORIGINAL"
            elif action == "DISCARD":
                flagged.status = "RESOLVED_DISCARD"
            else:
                flagged.status = f"RESOLVED_{action}"

            session.commit()
            session.refresh(flagged)
            return flagged
