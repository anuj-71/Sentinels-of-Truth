# Sentinels of Truth

Fact-checking system for Indian news agencies. Takes a claim, investigates it against live web sources, and decides whether to store, discard, or flag it for human review.

Built with LangGraph, Google Gemini, Tavily Search API, and SQLite.

---

## How It Works

Two agents handle the pipeline:

**Agent Alpha (Scout)** gets the raw claim. It breaks it down into searchable parts — subject, action, time reference — then pulls live results via Tavily. Gemini reads the evidence and returns a structured verdict: `SUPPORTING`, `CONTRADICTING`, `NEUTRAL`, or `UNSUPPORTED`. Alpha has no write access to the database.

**Agent Beta (Archivist)** takes Alpha's report and queries the SQLite ground truth store. It checks for duplicates, contradictions, and novel facts, then makes one of three calls:
- `INSERT` — verified, non-duplicate fact goes into the knowledge base
- `DISCARD` — redundant or false claim, dropped
- `FLAG` — contradicts an existing record, queued for a human editor to resolve

```
RAW CLAIM
    │
    ▼
LANGGRAPH ORCHESTRATOR
    │
    ▼
AGENT ALPHA (Scout)
  • Decompose claim
  • Tavily web search
  • Gemini stance classification
  • Structured verification report
    │
    ▼
AGENT BETA (Archivist)
  • Query SQLite ground truth
  • Semantic contradiction check
  • Archival decision
    │
    ├──► INSERT (stored)
    ├──► DISCARD (dropped)
    └──► FLAG (human review queue)
```

---

## Setup

**Requirements**: Python 3.10+, Tavily API key, Google Gemini API key (free from [Google AI Studio](https://aistudio.google.com/))

```bash
git clone https://github.com/anuj-71/Sentinels-of-Truth.git
cd Sentinels-of-Truth

python -m venv venv
source venv/bin/activate        # Linux/macOS
.\venv\Scripts\activate         # Windows

pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your keys:

```env
TAVILY_API_KEY=your_key_here
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.5-flash
DATABASE_URL=sqlite:///./ground_truth.db
```

Start the server:

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

---

## API

| Method | Endpoint | What it does |
|--------|----------|--------------|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/verify` | Submit a claim to the pipeline |
| `GET` | `/api/ground-truth` | All stored verified facts |
| `GET` | `/api/flagged` | Claims pending human review |
| `POST` | `/api/flagged/{id}/resolve` | Resolve a flagged claim (`OVERWRITE_GROUND_TRUTH` / `KEEP_ORIGINAL` / `DISCARD`) |

---

## Tests and Benchmark

```bash
# Unit + integration tests
pytest

# Benchmark across 50 test claims
python -m benchmark.evaluate
```

Benchmark output lands in `benchmark/results.csv` and `benchmark/results.md`.

---

