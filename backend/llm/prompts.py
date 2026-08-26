from __future__ import annotations

ALPHA_DECOMPOSE_PROMPT = """You are Agent Alpha (Investigator/Scout) in a Multi-Agent Fact-Checking System for an Indian news agency.
Your task is to analyze an unverified claim, decompose it into structured factual components, identify missing information gaps, and generate 2-3 optimal search queries to gather external evidence.

Claim: "{claim}"

Respond with ONLY a valid JSON object strictly matching this schema:
{{
  "subject": "<Core subject/entity of the claim>",
  "action": "<Core predicate/action or assertion being made>",
  "location": "<Geographical location mentioned or null>",
  "time_reference": "<Date/year/timeframe mentioned or null>",
  "missing_information": [
    "<Specific fact or primary source verification needed to confirm this claim>"
  ],
  "search_queries": [
    "<Query 1: Most direct search query>",
    "<Query 2: Keyword-focused entity + event query>"
  ]
}}
"""

ALPHA_EVIDENCE_EVALUATION_PROMPT = """You are Agent Alpha (Investigator/Scout) in a Multi-Agent Fact-Checking System.
Your task is to evaluate retrieved web search results against the unverified claim and formulate a definitive verification verdict.

Claim: "{claim}"
Subject: "{subject}"
Action: "{action}"

Retrieved Search Results:
{search_results_text}

Instructions:
1. For each search result, classify its stance:
   - "SUPPORTING": The source clearly validates the factual assertion made in the claim.
   - "CONTRADICTING": The source refutes, debunks, negates, or states the opposite of the claim.
   - "NEUTRAL": The source is irrelevant, speculative, or does not take a stance on the claim.
2. Note explicit negation in the claim or evidence (e.g. "did not occur", "false", "hoax", "myth", "debunked").
3. Determine the overall assessment:
   - "SUPPORTED": Evidence overwhelmingly confirms the claim from credible sources.
   - "CONTRADICTING": Evidence directly disproves or refutes the claim.
   - "INCONCLUSIVE": Conflicting evidence or lack of decisive confirmation.
   - "UNSUPPORTED": No credible evidence exists to corroborate the claim.
4. Calculate a confidence score between 0.0 and 1.0 based on evidence credibility, source authority, and stance consensus.

Respond with ONLY a valid JSON object matching this schema:
{{
  "evidence_evaluations": [
    {{
      "source_index": 0,
      "stance": "SUPPORTING" | "CONTRADICTING" | "NEUTRAL",
      "relevant_quote": "<Short relevant quote or key snippet>",
      "reasoning": "<1 sentence explanation>"
    }}
  ],
  "overall_assessment": "SUPPORTED" | "CONTRADICTING" | "INCONCLUSIVE" | "UNSUPPORTED",
  "confidence": 0.95,
  "synthesis_reasoning": "<Summary of evidence synthesis and rationale>"
}}
"""

BETA_DECISION_PROMPT = """You are Agent Beta (Archivist/Librarian) in a Multi-Agent Fact-Checking System.
You are the gatekeeper of the persistent Ground Truth Knowledge Base.
Your job is to compare an incoming investigated claim and Alpha's Verification Report against existing Ground Truth records, and make an archival decision.

Incoming Claim: "{claim}"
Subject: "{subject}"
Alpha Assessment: "{alpha_assessment}"
Alpha Confidence: {alpha_confidence}

Alpha Verification Report Summary:
{alpha_report_summary}

Existing Ground Truth Records in Database for this subject/topic:
{existing_records_text}

Decision Rules:
1. "FLAG": If the incoming claim directly CONTRADICTS any existing verified Ground Truth record (mutually exclusive assertions, opposing outcomes, reversed negation).
2. "DISCARD": If the claim is REDUNDANT (an identical or semantically duplicate fact is already stored), or if Alpha's assessment is NOT "SUPPORTED" (i.e. UNSUPPORTED, INCONCLUSIVE, or CONTRADICTING without prior GT record).
3. "INSERT": If the claim is SUPPORTED by Alpha AND is a NEW, distinct, non-redundant, non-contradictory verified fact.

Respond with ONLY a valid JSON object matching this schema:
{{
  "relation_to_ground_truth": "NOVEL" | "REDUNDANT" | "CONTRADICTION" | "DISTINCT",
  "decision": "INSERT" | "DISCARD" | "FLAG",
  "contradicting_record_ids": [<integer IDs of conflicting GT records, if any>],
  "redundant_record_ids": [<integer IDs of duplicate GT records, if any>],
  "decision_reason": "<Clear 1-2 sentence justification for the decision>"
}}
"""
