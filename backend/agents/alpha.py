from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from backend.database.evidence import find_evidence, save_evidence
from backend.graph.state import HistoryEntry, InvestigationState
from backend.llm.client import GeminiClient, LLMClient, get_llm_client
from backend.llm.prompts import (
    ALPHA_DECOMPOSE_PROMPT,
    ALPHA_EVIDENCE_EVALUATION_PROMPT,
)
from backend.tools.search import SearchResult, SearchTool, get_default_search_tool

logger = logging.getLogger(__name__)

_STOP_WORDS = {
    "the", "is", "in", "at", "of", "on", "and", "a", "an", "to", "for",
    "with", "that", "this", "it", "does", "do", "did", "are", "was", "were",
    "has", "have", "had", "been", "by", "its", "their", "our", "around", "about",
    "into", "from", "as", "be", "or", "but", "so", "also", "then", "than", "which",
}

_TENSE_NORM: dict[str, str] = {
    "wins": "win",        "winning": "win",        "won": "win",
    "loses": "lose",      "losing": "lose",        "lost": "lose",
    "launches": "launch", "launching": "launch",   "launched": "launch",
    "cancels": "cancel",  "cancelling": "cancel",   "cancelled": "cancel",
    "succeeds": "succeed","succeeding": "succeed", "succeeded": "succeed",
    "fails": "fail",      "failing": "fail",       "failed": "fail",
    "increases": "increase", "increasing": "increase", "increased": "increase",
    "decreases": "decrease", "decreasing": "decrease", "decreased": "decrease",
    "approves": "approve",  "approving": "approve",  "approved": "approve",
    "rejects": "reject",    "rejecting": "reject",   "rejected": "reject",
    "confirms": "confirm",  "confirming": "confirm", "confirmed": "confirm",
    "denies": "deny",      "denying": "deny",       "denied": "deny",
    "starts": "start",     "starting": "start",     "started": "start",
    "stops": "stop",       "stopping": "stop",      "stopped": "stop",
    "signs": "sign",       "signing": "sign",       "signed": "sign",
    "revolves": "revolve", "revolving": "revolve",  "revolved": "revolve",
    "orbits": "orbit",     "orbiting": "orbit",     "orbited": "orbit",
    "builds": "build",     "building": "build",     "built": "build",
    "pumps": "pump",       "pumping": "pump",       "pumped": "pump",
    "produces": "produce", "producing": "produce",  "produced": "produce",
    "travels": "travel",   "traveling": "travel",   "travelled": "travel", "traveled": "travel",
    "located": "locate",   "locates": "locate",     "locating": "locate",
    "inaugurates": "inaugurate", "inaugurated": "inaugurate",
}

_OPPOSITE_PAIRS = [
    ({"win"},      {"lose", "loss", "defeat", "beaten"}),
    ({"succeed"},  {"fail", "failure"}),
    ({"increase"}, {"decrease", "drop", "fall"}),
    ({"approve"},  {"reject", "veto"}),
    ({"confirm"},  {"deny", "refute"}),
    ({"launch"},   {"cancel", "scrap", "abort"}),
    ({"start"},    {"stop", "halt"}),
    ({"accept"},   {"reject", "decline"}),
    ({"build"},    {"destroy", "demolish"}),
    ({"pass"},     {"fail"}),
]

_FUTURE_INDICATORS = {
    "planning", "plans", "plan", "will", "upcoming", "proposed",
    "scheduled", "intends", "intend", "intended", "expected", "hopes",
}

_EXCLUSIVE_MODIFIERS = {
    "only", "sole", "solely", "exclusively", "unique", "uniquely", "exactly",
}

_COMPARATIVES = {
    "faster", "slower", "larger", "smaller", "bigger", "taller", "shorter",
    "higher", "lower", "older", "younger", "greater", "less", "fewer", "more",
    "better", "worse", "heavier", "lighter", "deeper", "shallower", "hotter", "colder",
}

_AUTHORITATIVE_DOMAINS = [
    "nasa.gov", ".gov", ".edu", "reuters.com", "bbc.com", "bbc.co.uk",
    "apnews.com", "britannica.com", "nationalgeographic.com", "who.int",
    "wikipedia.org", "factcheck.org", "snopes.com", "nature.com",
    "science.org", "mayoclinic.org", "nih.gov", "ncbi.nlm.nih.gov",
    "thehindu.com", "worldhistory.org", "unesco.org", "isro.gov.in",
]

_REFUTATION_PHRASES = [
    "false", "fake", "hoax", "debunked", "incorrect", "untrue",
    "misleading", "no evidence", "myth", "conspiracy", "fiction",
    "not true", "contrary to", "misconception", "doesn't produce",
    "does not produce", "doesn't really produce", "doesn't mean",
    "wrong", "disproved", "fabricated", "doesn't travel", "does not travel",
]

_MAIN_VERB_PATTERNS = [
    r"\b(is\s+located|are\s+located|was\s+located|were\s+located)\b",
    r"\b(is\s+not\s+located|are\s+not\s+located)\b",
    r"\b(does\s+not\s+produce|does\s+not\s+revolve|does\s+not\s+travel|does\s+not\s+pump|does\s+not\s+orbit)\b",
    r"\b(doesn't\s+produce|doesn't\s+revolve|doesn't\s+travel|doesn't\s+pump|doesn't\s+orbit)\b",
    r"\b(is|are|was|were|pumps?|travels?|produces?|revolves?|orbits?|inaugurated|visited|signed|launched|hosted|won|lost|died|held|built|contains?|causes?|discovered|defeated)\b",
]

_NEGATION_PREFIXES = (
    "does not ", "do not ", "did not ", "is not ", "are not ",
    "was not ", "were not ", "will not ", "cannot ", "can't ",
    "don't ", "doesn't ", "didn't ", "won't ", "hasn't ", "haven't ", "not ",
)


def _strip_negation_prefix(action: str) -> str:
    lower = action.lower()
    for prefix in _NEGATION_PREFIXES:
        if lower.startswith(prefix):
            return action[len(prefix):].strip()
    return action


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"\b\w+\b", text.lower())
    return {_TENSE_NORM.get(w, w) for w in words if w not in _STOP_WORDS}


def _normalize_phrase(text: str) -> str:
    words = re.findall(r"\b\w+\b", text.lower())
    return " ".join(_TENSE_NORM.get(w, w) for w in words if w not in _STOP_WORDS)


@dataclass
class ClaimComponents:
    subject: str
    action: str
    location: Optional[str]
    time_reference: Optional[str]
    raw_claim: str
    missing_info: list[str] = field(default_factory=list)
    suggested_queries: list[str] = field(default_factory=list)


class AlphaAgent:
    def __init__(
        self,
        search_tool: Optional[SearchTool] = None,
        llm_client: Optional[LLMClient] = None,
        max_search_results: int = 5,
    ) -> None:
        self._search_tool = search_tool
        self._llm = llm_client or get_llm_client()
        self._max_results = max_search_results

    def run(self, state: InvestigationState) -> InvestigationState:
        claim = state["claim"]
        history: list[HistoryEntry] = list(state["history"])

        # 1. Parse & Decompose Claim
        components = self._parse_claim(claim)
        self._add_history(
            history,
            "parse_claim",
            f"Parsed subject='{components.subject}', action='{components.action}', "
            f"location='{components.location}', time='{components.time_reference}'",
        )

        missing = self._identify_missing_information(components)
        self._add_history(
            history,
            "identify_missing_information",
            f"Identified {len(missing)} informational gap(s).",
        )

        # 2. Search Query Formulation
        queries = self._build_search_queries(components)
        self._add_history(
            history,
            "build_search_queries",
            f"Generated {len(queries)} search query(ies): {queries}",
        )

        # 3. Retrieve External Evidence
        reuse_evidence = state.get("reuse_evidence", False)
        saved = find_evidence(claim) if reuse_evidence else []
        deduped_results = [SearchResult(result) for result in saved] if saved else self._search(queries)
        if reuse_evidence and not saved and deduped_results:
            save_evidence(claim, deduped_results)
        evidence_action = "reuse_evidence" if saved else "execute_search"
        self._add_history(
            history,
            evidence_action,
            f"Reused {len(saved)} saved source(s) for this claim."
            if saved else f"Retrieved {len(deduped_results)} unique search result(s).",
        )

        # 4. Evaluate Evidence (LLM-driven with heuristic fallback)
        eval_data = (self._evaluate_evidence(components, deduped_results) if deduped_results
                     else self._evaluate_evidence_fallback(components, []))
        self._add_history(
            history,
            "evaluate_evidence",
            f"Assessment: {eval_data['assessment']} (score/conf: {eval_data.get('confidence', 0.0):.2f})",
        )

        # 5. Formulate Verification Report
        report = self._build_verification_report(components, missing, eval_data)
        self._add_history(
            history,
            "produce_verification_report",
            "Generated structured Verification Report.",
        )

        confidence = eval_data.get("confidence", 0.0)
        self._add_history(
            history,
            "score_confidence",
            f"Calculated confidence score: {confidence:.2f}",
        )

        return {
            **state,
            "subject": components.subject,
            "assessment": eval_data["assessment"],
            "missing_information": missing,
            "search_results": [dict(r) for r in deduped_results],
            "evidence_reused": bool(saved),
            "verification_report": report,
            "confidence": confidence,
            "history": history,
        }

    def _search(self, queries: list[str]) -> list[SearchResult]:
        all_results: list[SearchResult] = []
        tool_to_use = self._search_tool or get_default_search_tool()
        completed = 0
        for query in queries:
            try:
                all_results.extend(tool_to_use.search(query, max_results=self._max_results))
                completed += 1
            except Exception:
                logger.warning("An evidence query failed.")
        if queries and not completed:
            raise RuntimeError("Evidence search was unavailable.")

        # Deduplicate search results by URL or title
        seen_keys = set()
        deduped_results: list[SearchResult] = []
        for r in all_results:
            key = r.get("source") or r.get("title")
            if key not in seen_keys:
                seen_keys.add(key)
                deduped_results.append(r)

        return deduped_results

    def _add_history(self, history: list[HistoryEntry], action: str, detail: str) -> None:
        history.append(
            {
                "agent": "Alpha",
                "action": action,
                "detail": detail,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def _parse_claim(self, claim: str) -> ClaimComponents:
        text = claim.strip()
        if not text:
            return ClaimComponents(
                subject="Unknown",
                action="",
                location=None,
                time_reference=None,
                raw_claim=claim,
                missing_info=[],
                suggested_queries=[],
            )

        is_live_run = self._search_tool is None or type(self._search_tool).__name__ in ("TavilySearchTool", "ExaSearchTool")
        if is_live_run and isinstance(self._llm, GeminiClient) and self._llm.is_available:
            try:
                prompt = ALPHA_DECOMPOSE_PROMPT.format(claim=claim)
                data = self._llm.generate_json(prompt)
                return ClaimComponents(
                    subject=data.get("subject") or "General",
                    action=data.get("action") or claim,
                    location=data.get("location"),
                    time_reference=data.get("time_reference"),
                    raw_claim=claim,
                    missing_info=data.get("missing_information") or [],
                    suggested_queries=data.get("search_queries") or [claim],
                )
            except Exception as e:
                logger.warning(f"LLM claim decomposition failed, using fallback: {e}")

        # Deterministic regex parsing
        location: Optional[str] = None
        loc_match = re.search(r"\b(?:in|at|near|to)\s+([A-Z][a-zA-Z]*(?:\s+[A-Z][a-zA-Z]*)*)\b", text)
        if loc_match:
            location = loc_match.group(1)

        time_pattern = re.compile(
            r"\b(\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?"
            r"|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?"
            r"|Nov(?:ember)?|Dec(?:ember)?)\s+\d{4}|\b(?:19|20)\d{2}\b)",
            re.IGNORECASE,
        )
        time_match = time_pattern.search(text)
        time_reference = time_match.group(0) if time_match else None

        earliest_idx = -1
        for pat in _MAIN_VERB_PATTERNS:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                if earliest_idx == -1 or m.start() < earliest_idx:
                    earliest_idx = m.start()

        if earliest_idx > 0:
            subject = text[:earliest_idx].strip(" ,.")
            action = text[earliest_idx:].strip(" ,.")
        else:
            words = text.split()
            if len(words) > 1 and words[0].lower() in {"the", "a", "an"}:
                subject = " ".join(words[:2]).strip(" ,.")
                action = " ".join(words[2:]).strip(" ,.")
            else:
                subject = words[0].strip(" ,.") if words else "Unknown"
                action = " ".join(words[1:]).strip(" ,.") if len(words) > 1 else ""

        return ClaimComponents(
            subject=subject,
            action=action,
            location=location,
            time_reference=time_reference,
            raw_claim=claim,
        )

    def _identify_missing_information(self, components: ClaimComponents) -> list[str]:
        if components.missing_info:
            return components.missing_info

        gaps: list[str] = []
        event_indicators = ["inaugurated", "visited", "signed", "launched", "hosted", "won", "lost", "died", "held"]
        is_event = any(ind in components.action.lower() for ind in event_indicators)

        if is_event:
            if not components.time_reference:
                gaps.append("Specific date or time reference for the claimed event")
            if not components.location:
                gaps.append("Specific geographic location where the event took place")

        if len(components.action.split()) < 3:
            gaps.append("Detailed contextual description of the claimed action")

        gaps.append(f"Official or credible source verification for: '{components.raw_claim}'")
        return gaps

    def _build_search_queries(self, components: ClaimComponents) -> list[str]:
        if components.suggested_queries:
            return components.suggested_queries

        queries: list[str] = []
        primary = components.raw_claim.strip(" .,;\"'")
        queries.append(primary[:200])

        clean_combined = f"{components.subject} {components.action}".strip(" .,;\"'")
        if clean_combined and clean_combined.lower() != primary.lower():
            queries.append(clean_combined[:200])

        if components.location and components.time_reference:
            queries.append(f"{components.subject} {components.location} {components.time_reference}")
        elif components.location:
            queries.append(f"{components.subject} {components.location}")
        elif components.time_reference:
            queries.append(f"{components.subject} {components.time_reference}")

        return list(dict.fromkeys(queries))

    def _evaluate_evidence(self, components: ClaimComponents, results: list[SearchResult]) -> dict:
        if not results:
            return {
                "supporting": [],
                "contradicting": [],
                "neutral": [],
                "score": 0.0,
                "confidence": 0.0,
                "assessment": "UNSUPPORTED",
                "synthesis_reasoning": "No external evidence could be retrieved for this claim.",
            }

        # Try LLM evidence evaluation for live runs
        is_live_run = self._search_tool is None or type(self._search_tool).__name__ in ("TavilySearchTool", "ExaSearchTool")
        if is_live_run and isinstance(self._llm, GeminiClient) and self._llm.is_available:
            try:
                results_text = "\n\n".join(
                    f"[{i+1}] Title: {r.get('title')}\nSource: {r.get('source')}\nSnippet: {r.get('content')}"
                    for i, r in enumerate(results)
                )
                prompt = ALPHA_EVIDENCE_EVALUATION_PROMPT.format(
                    claim=components.raw_claim,
                    subject=components.subject,
                    action=components.action,
                    search_results_text=results_text,
                )
                data = self._llm.generate_json(prompt)

                eval_list = data.get("evidence_evaluations", [])
                supporting, contradicting, neutral = [], [], []

                for ev in eval_list:
                    idx = ev.get("source_index", 0)
                    if 0 <= idx < len(results):
                        item = dict(results[idx])
                        item["stance"] = ev.get("stance", "NEUTRAL")
                        item["quote"] = ev.get("relevant_quote", "")
                        item["reasoning"] = ev.get("reasoning", "")
                        if item["stance"] == "SUPPORTING":
                            supporting.append(item)
                        elif item["stance"] == "CONTRADICTING":
                            contradicting.append(item)
                        else:
                            neutral.append(item)

                assessment = data.get("overall_assessment", "INCONCLUSIVE")
                confidence = float(data.get("confidence", 0.75))

                return {
                    "supporting": supporting,
                    "contradicting": contradicting,
                    "neutral": neutral,
                    "score": len(supporting) - len(contradicting),
                    "confidence": confidence,
                    "assessment": assessment,
                    "synthesis_reasoning": data.get("synthesis_reasoning", ""),
                }
            except Exception as e:
                logger.warning(f"LLM evidence evaluation failed, using rule-based fallback: {e}")

        # Rule-based fallback
        return self._evaluate_evidence_fallback(components, results)

    def _evaluate_evidence_fallback(self, components: ClaimComponents, results: list[SearchResult]) -> dict:
        eval_data: dict = {
            "supporting": [],
            "contradicting": [],
            "neutral": [],
            "score": 0.0,
            "confidence": 0.0,
            "assessment": "INCONCLUSIVE",
            "synthesis_reasoning": "Evaluated using deterministic rule matching and domain authority weighting.",
        }

        claim_lower = components.raw_claim.lower()
        negation_markers = [" not ", "n't ", " no ", " never ", " false", " debunked", " hoax", " myth"]
        claim_is_negated = any(marker in f" {claim_lower} " for marker in negation_markers)

        positive_action = _strip_negation_prefix(components.action)
        sub_tokens = _tokenize(components.subject)
        action_tokens = _tokenize(positive_action)
        all_claim_tokens = sub_tokens | action_tokens

        norm_positive_action = _normalize_phrase(positive_action)
        claim_words_raw = set(re.findall(r"\b\w+\b", claim_lower))
        exclusive_present_in_claim = claim_words_raw & _EXCLUSIVE_MODIFIERS

        for r in results:
            title = r.get("title", "")
            content = r.get("content", "")
            url = r.get("source", "").lower()
            full_text = f"{title} {content}".lower()
            text_tokens = _tokenize(full_text)
            raw_words = set(re.findall(r"\b\w+\b", full_text))
            norm_full_text = _normalize_phrase(full_text)

            has_refutation = any(ref in full_text for ref in _REFUTATION_PHRASES)

            # Generalized antonym detection across all claim and action tokens
            has_opposite = False
            for group_a, group_b in _OPPOSITE_PAIRS:
                if (action_tokens & group_a and text_tokens & group_b) or \
                   (action_tokens & group_b and text_tokens & group_a) or \
                   (all_claim_tokens & group_a and text_tokens & group_b) or \
                   (all_claim_tokens & group_b and text_tokens & group_a):
                    has_opposite = True
                    break

            has_future_signal = bool(raw_words & _FUTURE_INDICATORS)
            missing_exclusive = False
            if exclusive_present_in_claim and not (exclusive_present_in_claim & raw_words):
                missing_exclusive = True

            sub_overlap = len(sub_tokens & text_tokens) / len(sub_tokens) if sub_tokens else 0.0
            act_overlap = len(action_tokens & text_tokens) / len(action_tokens) if action_tokens else 0.0
            total_overlap = len(all_claim_tokens & text_tokens) / len(all_claim_tokens) if all_claim_tokens else 0.0

            # Generalized comparative relation inversion (e.g., A is faster than B vs evidence says B is faster than A)
            has_comparative_inversion = False
            comp_in_claim = action_tokens & _COMPARATIVES
            if comp_in_claim and sub_tokens:
                other_tokens = (all_claim_tokens - sub_tokens - comp_in_claim) - _STOP_WORDS
                for c in comp_in_claim:
                    for a in (sub_tokens - _STOP_WORDS):
                        for b in other_tokens:
                            if len(a) > 2 and len(b) > 2:
                                pat_inv = rf"\b{re.escape(b)}\b\s+(?:\w+\s+){{0,4}}{re.escape(c)}\s+(?:than\s+)?{re.escape(a)}\b"
                                if re.search(pat_inv, full_text):
                                    has_comparative_inversion = True
                                    break
                        if has_comparative_inversion:
                            break
                    if has_comparative_inversion:
                        break

            # Generalized relational entity inversion across transitive verbs
            # e.g., claim: Entity_A Verb Entity_B vs evidence: Entity_B Verb Entity_A
            has_relational_inversion = False
            verbs_in_claim = action_tokens & {"revolve", "orbit", "defeat", "beat", "surround", "contain", "compose"}
            if verbs_in_claim and sub_tokens:
                other_tokens = (all_claim_tokens - sub_tokens - verbs_in_claim) - _STOP_WORDS
                for v in verbs_in_claim:
                    for a in (sub_tokens - _STOP_WORDS):
                        for b in other_tokens:
                            if len(a) > 2 and len(b) > 2:
                                pat_inv = rf"\b{re.escape(b)}\b\s+(?:\w+\s+){{0,4}}{re.escape(v)}\w*\s+(?:\w+\s+){{0,4}}{re.escape(a)}\b"
                                pat_dir = rf"\b{re.escape(a)}\b\s+(?:\w+\s+){{0,4}}{re.escape(v)}\w*\s+(?:\w+\s+){{0,4}}{re.escape(b)}\b"
                                if re.search(pat_inv, full_text) and not re.search(pat_dir, full_text):
                                    has_relational_inversion = True
                                    break
                        if has_relational_inversion:
                            break
                    if has_relational_inversion:
                        break

            if (has_refutation or has_opposite or has_comparative_inversion) and (sub_overlap >= 0.4 or total_overlap >= 0.35):
                stance_on_prop = "FALSE"
            elif has_future_signal or missing_exclusive or has_relational_inversion:
                stance_on_prop = "NEUTRAL"
            elif sub_overlap >= 0.5 and act_overlap >= 0.5 and total_overlap >= 0.5:
                stance_on_prop = "TRUE"
            elif (sub_tokens & text_tokens) and act_overlap >= 0.6 and total_overlap >= 0.5:
                stance_on_prop = "TRUE"
            else:
                stance_on_prop = "NEUTRAL"

            if claim_is_negated:
                result_stance = "CONTRADICTING" if stance_on_prop == "TRUE" else ("SUPPORTING" if stance_on_prop == "FALSE" else "NEUTRAL")
            else:
                result_stance = "SUPPORTING" if stance_on_prop == "TRUE" else ("CONTRADICTING" if stance_on_prop == "FALSE" else "NEUTRAL")

            is_auth = any(dom in url for dom in _AUTHORITATIVE_DOMAINS)
            weight = 2.0 if is_auth else 1.0

            item = dict(r)
            item["stance"] = result_stance
            if result_stance == "SUPPORTING":
                eval_data["supporting"].append(item)
                eval_data["score"] += weight
            elif result_stance == "CONTRADICTING":
                eval_data["contradicting"].append(item)
                eval_data["score"] -= weight
            else:
                eval_data["neutral"].append(item)

        has_auth_support = any(
            any(dom in r.get("source", "").lower() for dom in _AUTHORITATIVE_DOMAINS)
            for r in eval_data["supporting"]
        )

        if eval_data["contradicting"] and not eval_data["supporting"]:
            eval_data["assessment"] = "CONTRADICTING"
        elif eval_data["contradicting"] and eval_data["supporting"]:
            eval_data["assessment"] = "INCONCLUSIVE"
        elif eval_data["supporting"]:
            if eval_data["score"] >= 2.0 or has_auth_support:
                eval_data["assessment"] = "SUPPORTED"
            else:
                eval_data["assessment"] = "INCONCLUSIVE"
        else:
            eval_data["assessment"] = "UNSUPPORTED"

        eval_data["confidence"] = self._score_confidence_fallback(eval_data)
        return eval_data

    def _score_confidence_fallback(self, eval_data: dict) -> float:
        if eval_data["assessment"] in ("UNSUPPORTED", "CONTRADICTING") and not eval_data["contradicting"]:
            return 0.1

        score = abs(eval_data["score"])
        total = len(eval_data["supporting"]) + len(eval_data["contradicting"])
        if total == 0:
            return 0.0

        confidence = min(0.9, (score / (total * 2.0)) * 0.8 + 0.1)
        if len(eval_data["contradicting"]) == 0 and len(eval_data["supporting"]) >= 2:
            confidence = max(confidence, 0.85)
        if len(eval_data["contradicting"]) > 0 and len(eval_data["supporting"]) > 0:
            confidence *= 0.5

        return round(confidence, 2)

    def _build_verification_report(
        self,
        components: ClaimComponents,
        missing: list[str],
        eval_data: dict,
    ) -> str:
        def format_list(items: list[dict]) -> str:
            if not items:
                return "  None found."
            lines = []
            for r in items:
                quote = f": \"{r.get('quote')}\"" if r.get("quote") else ""
                lines.append(f"  - {r.get('title', 'No title')} ({r.get('source', 'Unknown')}){quote}")
            return "\n".join(lines)

        missing_text = "\n".join(f"  - {g}" for g in missing) if missing else "  None identified."
        total_evidence = len(eval_data["supporting"]) + len(eval_data["contradicting"]) + len(eval_data["neutral"])
        reasoning = eval_data.get("synthesis_reasoning") or f"Evaluated evidence across {total_evidence} sources."

        return (
            "=== ALPHA VERIFICATION REPORT ===\n\n"
            f"CLAIM:\n  {components.raw_claim}\n\n"
            f"PARSED COMPONENTS:\n"
            f"  Subject        : {components.subject}\n"
            f"  Action         : {components.action}\n"
            f"  Location       : {components.location or 'Not identified'}\n"
            f"  Time reference : {components.time_reference or 'Not identified'}\n\n"
            f"MISSING INFORMATION:\n{missing_text}\n\n"
            f"EVIDENCE FOUND ({total_evidence} result(s)):\n"
            f"  Supporting    : {len(eval_data['supporting'])}\n"
            f"  Contradicting : {len(eval_data['contradicting'])}\n"
            f"  Neutral       : {len(eval_data['neutral'])}\n\n"
            f"EVIDENCE SUPPORTING THE CLAIM:\n{format_list(eval_data['supporting'])}\n\n"
            f"EVIDENCE CONTRADICTING THE CLAIM:\n{format_list(eval_data['contradicting'])}\n\n"
            f"SYNTHESIS & REASONING:\n  {reasoning}\n\n"
            f"ALPHA ASSESSMENT: {eval_data['assessment']}\n"
            "================================="
        )


default_alpha = AlphaAgent()
