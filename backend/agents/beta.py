from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Optional

from backend.database.repository import GroundTruthRepository
from backend.graph.state import HistoryEntry, InvestigationState
from backend.llm.client import GeminiClient, LLMClient, get_llm_client
from backend.llm.prompts import BETA_DECISION_PROMPT

logger = logging.getLogger(__name__)

_STOP_WORDS = {
    "the", "is", "in", "at", "of", "on", "and", "a", "an", "to", "for",
    "with", "that", "this", "it", "does", "do", "did", "are", "was", "were",
    "has", "have", "been", "by", "its", "their", "our", "around", "about",
    "from", "as", "or", "but", "so",
}

_NEGATIONS = {
    "not", "never", "no", "none", "isnt", "doesnt", "didnt", "hasnt",
    "cant", "wont", "wouldnt", "shouldnt", "cannot",
}

_TENSE_NORM: dict[str, str] = {
    "wins": "win",      "winning": "win",      "won": "win",
    "loses": "lose",    "losing": "lose",      "lost": "lose",
    "launches": "launch", "launching": "launch", "launched": "launch",
    "cancels": "cancel",  "cancelling": "cancel", "cancelled": "cancel",
    "succeeds": "succeed", "succeeding": "succeed", "succeeded": "succeed",
    "fails": "fail",    "failing": "fail",     "failed": "fail",
    "increases": "increase", "increasing": "increase", "increased": "increase",
    "decreases": "decrease", "decreasing": "decrease", "decreased": "decrease",
    "approves": "approve",  "approving": "approve",  "approved": "approve",
    "rejects": "reject",    "rejecting": "reject",   "rejected": "reject",
    "confirms": "confirm",  "confirming": "confirm", "confirmed": "confirm",
    "denies": "deny",    "denying": "deny",     "denied": "deny",
    "starts": "start",   "starting": "start",   "started": "start",
    "stops": "stop",     "stopping": "stop",    "stopped": "stop",
    "signs": "sign",     "signing": "sign",     "signed": "sign",
    "revolves": "revolve", "revolving": "revolve", "revolved": "revolve",
    "orbits": "orbit",   "orbiting": "orbit",   "orbited": "orbit",
    "builds": "build",   "building": "build",   "built": "build",
    "accepts": "accept", "accepting": "accept", "accepted": "accept",
    "announces": "announce", "announcing": "announce", "announced": "announce",
    "defeats": "defeat", "defeating": "defeat", "defeated": "defeat",
    "inaugurates": "inaugurate", "inaugurated": "inaugurate",
    "freezes": "freeze", "freezing": "freeze", "froze": "freeze", "frozen": "freeze",
    "boils": "boil",     "boiling": "boil",    "boiled": "boil",
    "melts": "melt",     "melting": "melt",    "melted": "melt",
    "locates": "locate", "locating": "locate", "located": "locate",
    "produces": "produce", "producing": "produce", "produced": "produce",
}

_ANTONYM_PAIRS = [
    ({"win"},      {"lose", "loss"}),
    ({"succeed"},  {"fail", "failure"}),
    ({"increase"}, {"decrease", "drop"}),
    ({"approve"},  {"reject", "veto"}),
    ({"confirm"},  {"deny", "refute"}),
    ({"launch"},   {"cancel", "scrap", "abort"}),
    ({"start"},    {"stop", "halt"}),
    ({"accept"},   {"reject", "decline"}),
    ({"build"},    {"destroy", "demolish"}),
    ({"pass"},     {"fail"}),
    ({"freeze"},   {"boil", "melt"}),
    ({"solid"},    {"liquid", "gas"}),
    ({"faster"},   {"slower"}),
    ({"larger", "largest", "bigger", "biggest"}, {"smaller", "smallest"}),
    ({"taller", "tallest", "higher", "highest"}, {"shorter", "shortest", "lower", "lowest"}),
    ({"hotter", "warm"},   {"colder", "cold", "cool"}),
    ({"true"},     {"false"}),
    ({"alive"},    {"dead"}),
]


def _normalize_claim(sentence: str) -> set[str]:
    words = re.findall(r"\b\w+\b", sentence.lower())
    result = set()
    for w in words:
        if w in _STOP_WORDS or w in _NEGATIONS:
            continue
        result.add(_TENSE_NORM.get(w, w))
    return result


class BetaAgent:
    def __init__(
        self,
        repository: Optional[GroundTruthRepository] = None,
        llm_client: Optional[LLMClient] = None,
    ) -> None:
        self._repository = repository or GroundTruthRepository()
        self._llm = llm_client or get_llm_client()

    def run(self, state: InvestigationState) -> InvestigationState:
        if not state.get("persist", True):
            return {
                **state,
                "decision": "PUBLIC_CHECK",
                "decision_reason": (
                    "Sources are available for repeat checks."
                    if state.get("search_results") else "No sources were available to save for a repeat check."
                ),
            }

        history: list[HistoryEntry] = list(state["history"])
        claim = state["claim"]
        claim_id = state.get("claim_id", "")
        subject = state.get("subject")
        status = state.get("assessment")
        report = state.get("verification_report") or ""
        confidence = state.get("confidence", 1.0)

        # Fallback parsing if needed
        if not subject:
            sub_match = re.search(r"Subject\s+:\s+(.*)", report)
            subject = sub_match.group(1).strip() if sub_match else "Unknown"

        if not status:
            stat_match = re.search(
                r"ALPHA ASSESSMENT:\s*(SUPPORTED|UNSUPPORTED|INCONCLUSIVE|CONTRADICTING)",
                report,
            )
            status = stat_match.group(1) if stat_match else "UNSUPPORTED"

        self._add_history(
            history,
            "inspect_alpha_output",
            f"Parsed subject='{subject}', assessment='{status}'",
        )

        existing_records = list(self._repository.find_similar_claims(subject))
        # Add semantic similarity matches as a second signal
        try:
            semantic_matches = self._repository.find_similar_claims_semantic(subject, claim, top_k=5)
            seen_ids = {r.id for r in existing_records}
            for sr in semantic_matches:
                if sr.id not in seen_ids:
                    existing_records.append(sr)
                    seen_ids.add(sr.id)
        except Exception as e:
            logger.debug(f"Semantic search in Beta fallback encountered: {e}")

        self._add_history(
            history,
            "query_ground_truth",
            f"Found {len(existing_records)} existing record(s) for subject '{subject}'",
        )

        database_matches = [
            {
                "id": r.id,
                "claim_id": r.claim_id,
                "subject": r.subject,
                "claim": r.claim,
                "verification_status": r.verification_status,
            }
            for r in existing_records
        ]
        contradictions: list[dict] = []

        decision = "DISCARD"
        decision_reason = ""

        # Try LLM-driven archival decision if available
        if isinstance(self._llm, GeminiClient) and self._llm.is_available and existing_records:
            try:
                records_text = "\n".join(
                    f"- ID {r.id}: \"{r.claim}\" (Status: {r.verification_status})"
                    for r in existing_records
                )
                prompt = BETA_DECISION_PROMPT.format(
                    claim=claim,
                    subject=subject,
                    alpha_assessment=status,
                    alpha_confidence=confidence,
                    alpha_report_summary=report[:600],
                    existing_records_text=records_text,
                )
                decision_data = self._llm.generate_json(prompt)
                decision = decision_data.get("decision", "DISCARD")
                decision_reason = decision_data.get("decision_reason", "")
                contra_ids = decision_data.get("contradicting_record_ids", [])

                for r in existing_records:
                    if r.id in contra_ids:
                        contradictions.append(
                            {
                                "id": r.id,
                                "claim_id": r.claim_id,
                                "subject": r.subject,
                                "claim": r.claim,
                                "verification_status": r.verification_status,
                            }
                        )
            except Exception as e:
                logger.warning(f"LLM Beta decision failed, using rule-based fallback: {e}")
                decision, decision_reason, contradictions = self._evaluate_archival_fallback(
                    claim, status, existing_records
                )
        else:
            decision, decision_reason, contradictions = self._evaluate_archival_fallback(
                claim, status, existing_records
            )

        # Database Execution
        if decision == "FLAG":
            contra_id = contradictions[0]["id"] if contradictions else None
            contra_claim = contradictions[0]["claim"] if contradictions else None
            self._repository.insert_flagged_claim(
                claim_id=claim_id,
                subject=subject,
                claim=claim,
                alpha_assessment=status,
                alpha_report=report,
                contradicting_ground_truth_id=contra_id,
                contradicting_ground_truth_claim=contra_claim,
            )
            self._add_history(
                history,
                "flag_for_review",
                f"Flagged claim queued for human review. Conflicts with GT Record ID: {contra_id}",
            )
        elif decision == "INSERT":
            self._repository.insert_claim(
                claim_id=claim_id,
                subject=subject,
                claim=claim,
                verification_status=status,
                evidence=report,
                confidence=confidence,
            )
            self._add_history(history, "insert_database", "Inserted new verified fact into Ground Truth.")
        else:
            self._add_history(history, "discard_claim", f"Discarded claim: {decision_reason}")

        self._add_history(
            history,
            "make_decision",
            f"Decision: {decision}. Reason: {decision_reason}",
        )

        return {
            **state,
            "decision": decision,
            "decision_reason": decision_reason,
            "database_matches": database_matches,
            "contradictions": contradictions,
            "history": history,
        }

    def _evaluate_archival_fallback(
        self, claim: str, status: str, existing_records: list
    ) -> tuple[str, str, list[dict]]:
        is_redundant = False
        is_contradiction = False
        contradictions: list[dict] = []

        for record in existing_records:
            rec_dict = {
                "id": record.id,
                "claim_id": record.claim_id,
                "subject": record.subject,
                "claim": record.claim,
                "verification_status": record.verification_status,
            }

            if record.claim.strip().lower() == claim.strip().lower():
                if record.verification_status == status:
                    is_redundant = True
                else:
                    is_contradiction = True
                    contradictions.append(rec_dict)
                continue

            relation = self._compare_claims(record.claim, claim)
            if relation == "CONTRADICTION":
                is_contradiction = True
                contradictions.append(rec_dict)
            elif relation == "REDUNDANT":
                is_redundant = True

        if is_contradiction:
            decision = "FLAG"
            decision_reason = "Claim contradicts existing verified facts in Ground Truth."
        elif is_redundant:
            decision = "DISCARD"
            decision_reason = "Claim is redundant with an existing fact in Ground Truth."
        elif status != "SUPPORTED":
            decision = "DISCARD"
            decision_reason = f"Claim is {status.lower()} by evidence; cannot be admitted to Ground Truth."
        else:
            decision = "INSERT"
            decision_reason = (
                "New distinct verified claim about an existing subject."
                if existing_records
                else "New supported claim admitted into Ground Truth."
            )

        return decision, decision_reason, contradictions

    def _add_history(self, history: list[HistoryEntry], action: str, detail: str) -> None:
        history.append(
            {
                "agent": "Beta",
                "action": action,
                "detail": detail,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def _compare_claims(self, existing: str, incoming: str) -> str:
        exist_lower = existing.lower().strip()
        in_lower = incoming.lower().strip()
        if exist_lower == in_lower:
            return "REDUNDANT"

        raw_exist = re.findall(r"\b\w+\b", exist_lower)
        raw_in = re.findall(r"\b\w+\b", in_lower)
        neg_exist = sum(1 for w in raw_exist if w in _NEGATIONS)
        neg_in = sum(1 for w in raw_in if w in _NEGATIONS)

        core_exist = _normalize_claim(existing)
        core_in = _normalize_claim(incoming)

        if not core_exist or not core_in:
            return "DISTINCT"

        # 1. Antonym detection
        for group_a, group_b in _ANTONYM_PAIRS:
            if (core_exist & group_a and core_in & group_b) or \
               (core_exist & group_b and core_in & group_a):
                return "CONTRADICTION"

        # 2. Extract numbers / quantities
        nums_exist = set(re.findall(r"\b\d+(?:\.\d+)?\b", exist_lower))
        nums_in = set(re.findall(r"\b\d+(?:\.\d+)?\b", in_lower))

        overlap = core_exist & core_in
        if overlap:
            non_num_overlap = overlap - nums_exist - nums_in
            non_num_exist = core_exist - nums_exist
            non_num_in = core_in - nums_in

            ratio_exist = len(overlap) / len(core_exist)
            ratio_in = len(overlap) / len(core_in)

            # Check numeric contradiction on high shared context
            if nums_exist and nums_in and not (nums_exist <= nums_in or nums_in <= nums_exist):
                if non_num_exist and non_num_in:
                    context_ratio = len(non_num_overlap) / min(len(non_num_exist), len(non_num_in))
                    if context_ratio >= 0.5:
                        return "CONTRADICTION"

            if ratio_exist >= 0.6 and ratio_in >= 0.6:
                if (neg_exist % 2) != (neg_in % 2):
                    return "CONTRADICTION"

            # Check mutually exclusive complement / entity substitution on high context
            # e.g., "capital of India is New Delhi" vs "capital of India is Mumbai"
            if len(overlap) >= 3 and (ratio_exist >= 0.5 or ratio_in >= 0.5):
                diff_exist = core_exist - core_in
                diff_in = core_in - core_exist
                if diff_exist and diff_in:
                    if any(len(w) > 2 for w in diff_exist) and any(len(w) > 2 for w in diff_in):
                        return "CONTRADICTION"

        if core_exist <= core_in and (neg_exist % 2) == (neg_in % 2):
            return "REDUNDANT"

        return "DISTINCT"


def _compare_claims_unit(existing: str, incoming: str) -> str:
    agent = BetaAgent.__new__(BetaAgent)
    return agent._compare_claims(existing, incoming)


default_beta = BetaAgent()
