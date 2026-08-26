# Sentinels of Truth

An Autonomous Multi-Agent Fact-Checking & Knowledge-Base System designed for an Indian news agency, powered by **LangGraph**, **Google Gemini**, **Tavily Search API**, and **SQLite**.

---

## Overview

**Sentinels of Truth** ingests unverified news claims, autonomously investigates them through real-time web retrieval and LLM-driven evidence synthesis, and manages a persistent **Ground Truth Knowledge Base**.

The system features two specialized agents orchestrated by LangGraph:
- **Agent Alpha — The Investigator (Scout)**: Decomposes claims, formulates search queries, retrieves external evidence via Tavily/Exa, and performs stance classification (`SUPPORTING`, `CONTRADICTING`, `NEUTRAL`, `UNSUPPORTED`). Alpha has strict read-only access (no database write permission).
- **Agent Beta — The Archivist (Librarian)**: Compares verified claims with existing Ground Truth facts in SQLite and makes one of three archival decisions:
  - **`INSERT`**: Novel, non-redundant, verified fact admitted to Ground Truth.
  - **`DISCARD`**: Redundant (duplicate fact already exists) or unverified/false claim.
  - **`FLAG`**: Contradicts an existing verified fact in Ground Truth $\rightarrow$ queued into the **Human Review & Conflict Resolution System**.

---

## Architecture Flow

```text
                     RAW CLAIM (User / News Feed)
                                  │
                                  ▼
 ┌─────────────────────────────────────────────────────────────────┐
 │                   LANGGRAPH STATE ORCHESTRATOR                  │
 │                                                                 │
 │   State: { claim_id, claim, subject, assessment, search_results,│
 │            verification_report, confidence, database_matches,   │
 │            contradictions, decision, history }                  │
 └────────────────────────────────┬────────────────────────────────┘
                                  │
                                  ▼
 ┌─────────────────────────────────────────────────────────────────┐
 │                      AGENT ALPHA (Scout)                        │
 │  1. Decompose claim into subject, predicate, temporal markers   │
 │  2. Execute targeted web searches (Tavily Search API)           │
 │  3. LLM Stance Classification & quote extraction                │
 │  4. Formulate structured Verification Report + Confidence Score │
 └────────────────────────────────┬────────────────────────────────┘
                                  │
                         VERIFICATION REPORT
                                  │
                                  ▼
 ┌─────────────────────────────────────────────────────────────────┐
 │                    AGENT BETA (Archivist)                       │
 │  1. Query SQLite Ground Truth database for subject matches      │
 │  2. LLM Semantic Comparison & Contradiction Detection           │
 │  3. Execute Archival Gate:                                      │
 │     • NOVEL & VERIFIED       ──► INSERT into Ground Truth       │
 │     • REDUNDANT / FALSE      ──► DISCARD                        │
 │     • CONTRADICTS EXISTING   ──► FLAG for Human Review          │
 └────────────────────────────────┬────────────────────────────────┘
                                  │
         ┌────────────────────────┼────────────────────────┐
         ▼                        ▼                        ▼
     [ INSERT ]              [ DISCARD ]               [ FLAG ]
  (Stored in SQLite)    (No duplicate records)   (Human Review Queue)
```

---

## Key Features

1. **Multi-Agent Separation of Concerns**: Strict architectural separation between research (Alpha) and database gatekeeping (Beta).
2. **LLM-Powered Reasoning (Gemini 1.5/2.5 Flash)**: Low-temperature structured JSON extraction for high fact-checking accuracy.
3. **Real-time Live Evidence Retrieval**: Powered by Tavily Search API with source credibility weighting.
4. **Human-in-the-Loop Conflict Resolution**: Web interface and API endpoints (`/api/flagged` and `/api/flagged/{id}/resolve`) to review and resolve contradictory claims.
5. **Quantitative Benchmark Suite (`benchmark/`)**: Automated evaluation script measuring Verification Accuracy, Precision, Recall, F1-Score, and Latency across 50+ Ground Truth test cases.
6. **Command Center Frontend**: Sleek dark-mode dashboard with real-time agent workflow visualizer, live Knowledge Base table, and Human Review inspector.

---

## Getting Started

### 1. Prerequisites
- Python 3.10+
- Tavily Search API Key (for live web search)
- Google Gemini API Key (free from [Google AI Studio](https://aistudio.google.com/))

### 2. Installation & Setup
```bash
# Clone the repository
git clone https://github.com/username/sentinels-of-truth.git
cd sentinels-of-truth

# Create virtual environment
python -m venv venv
.\venv\Scripts\activate       # On Windows
source venv/bin/activate       # On Linux/macOS

# Install dependencies
pip install -r requirements.txt
```

### 3. Environment Configuration
Create a `.env` file (copy from `.env.example`):
```env
# Search API Key
TAVILY_API_KEY=your_tavily_api_key_here

# Google Gemini LLM API Key
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash

# SQLite Database
DATABASE_URL=sqlite:///./ground_truth.db
```

### 4. Running the Web Application
```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open your browser at `http://127.0.0.1:8000`.

---

## Running the Automated Test Suite

The project includes unit tests, integration tests, and workflow tests with 100% offline fallback compatibility:

```bash
# Run all pytest suites
pytest
```

---

## Running the Quantitative Benchmark

To evaluate the system's accuracy, precision, recall, and decision distribution across the 50-item benchmark dataset:

```bash
python -m benchmark.evaluate
```

This generates:
- `benchmark/results.csv` (Raw per-claim test logs)
- `benchmark/results.md` (Formatted Markdown report with Accuracy, F1, and Confusion Matrix)

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service health check |
| `POST` | `/api/verify` | Submit an unverified claim to the LangGraph pipeline |
| `GET` | `/api/ground-truth` | Retrieve all verified records stored in Ground Truth |
| `GET` | `/api/flagged` | Retrieve all claims pending human review |
| `POST` | `/api/flagged/{id}/resolve` | Human editor resolution (`OVERWRITE_GROUND_TRUTH`, `KEEP_ORIGINAL`, `DISCARD`) |

---

## Submission Artifacts
- **Project Report**: Comprehensive research assessment report available in [REPORT.md](file:///e:/Sentinels%20of%20Truth/Sentinels-of-Truth/REPORT.md).
- **Benchmark Evaluation**: Dataset in `benchmark/dataset.json` and runner in `benchmark/evaluate.py`.
