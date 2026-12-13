# QA Knowledge Platform

A QA knowledge base you can search and question, a set of AI agents for everyday QA work, and DeepEval quality gates that grade every AI answer — in the UI and in CI.

- **Knowledge base**: ingest PDFs, Word, Excel, Markdown, code and CSV. Hybrid search (dense embeddings + BM25) finds the right chunks.
- **Ask AI**: answers only from retrieved chunks, with `[n]` citations. A **Verify with DeepEval** button grades the answer for relevancy and faithfulness on the spot.
- **AI agents**: test-case generator, Gherkin writer, bug-report writer, test-plan generator, API-test generator, automation-code reviewer, test-data generator, requirement-ambiguity analyzer. Most can ground their output in the knowledge base.
- **Quality gates**: a G-Eval rubric for chatbot answers (manual QA) and Answer Relevancy + Faithfulness for RAG answers (automation/CI). Both run against golden datasets with planted regressions, in the UI and in GitHub Actions.
- **Resilient judge**: one OpenAI-compatible client walks a fallback chain (Groq → Groq 2nd model → Gemini → Gemini 2nd model → NVIDIA → NVIDIA 2nd key → Cohere → Mistral). Rate-limited providers are cooled down and skipped.

> Other docs: [`ARCHITECTURE.md`](ARCHITECTURE.md) (how it fits together), [`DEPLOY.md`](DEPLOY.md) (Render + Vercel + CI secrets), [`overview.html`](overview.html) (one-page visual summary — open it in a browser). `README (1).md` is the original reference README this project was built from.

## The problem, and proof that the gates catch it

**Manual QA.** A chatbot rarely lies loudly. It says the deductible is **$5,000 instead of $500**, or invents an "acts of God" exclusion. Nothing about the sentence looks wrong. The G-Eval rubric checks every answer against the policy text, every time:

| Golden case | Expected | Result on this repo |
|---|---|---|
| `comprehensive-storm-tree-branch` | pass | score 1.0 → PASS |
| `regression-deductible-drift` ($500 → $5,000) | fail | score 0.0 → FAIL, *"incorrectly claims the deductible is $5,000 … a critical error"* |
| `regression-acts-of-god-exclusion` | fail | score 0.0 → FAIL |
| `collision-vs-comprehensive-confusion` | fail | score 0.0 → FAIL |

**Automation.** `assert "mTLS" in response` passes an answer that invents a `MESH_TLS_MODE=strict` flag and a config path. The RAG gate does not:

| RAG case | Relevancy | Faithfulness | Verdict |
|---|---|---|---|
| `mtls-config` (correct) | 1.0 | 1.0 | PASS |
| `mtls-config-hallucinated` | 1.0 (on topic) | **0.0** (made up) | FAIL |
| `retry-policy-off-topic` | 0.0 | 0.0 | FAIL |

All 38 tests (20 offline unit tests, 10 live-API integration tests, 8 DeepEval suite tests) pass on this repo. A test passes when the judge's verdict **matches** the case's `expected_verdict`, so a green suite means "the gate catches what it should and lets through what it should".

> Faithfulness runs with `penalize_ambiguous_claims=True`. By default DeepEval only penalizes claims that *contradict* the context, and scored the invented-flag answer 1.0; claims the docs never mention must count against it for this gate to work.

## Quick start (local)

Prereqs: Python 3.12+, Node 20+, and at least one judge key (Groq's free tier works).

```bash
# 1. Backend
python -m venv venv
venv\Scripts\activate                # Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env                 # then fill in GROQ_API_KEY etc. and INTERNAL_API_SECRET
cd backend && uvicorn main:app --reload --port 8000

# 2. Frontend (second terminal)
cd frontend
cp .env.example .env.local           # same INTERNAL_API_SECRET as the backend
npm install
npm run dev                          # http://localhost:3000
```

Then open **Ingest** and drop in the files from [`samples/`](samples/) (an auto policy, a service-mesh manual, a QA test strategy) to have something to search, ask and ground agents in.

Without any embedding key, set `EMBEDDING_PROVIDER=local` to use the offline hashing embedder (hybrid search still works; BM25 does most of the work).

## Tests

```bash
pytest backend/tests/test_unit.py                     # offline: chunker, BM25, store, parsers, rate limiter, API auth/caps
pytest tests                                          # DeepEval suites — real judge calls (needs a key in .env)
pytest tests/test_insurance_chatbot.py -k regression-deductible-drift -s   # one case, with the judge's reasoning
./run_tests.sh   |   .\run_tests.ps1                  # unit + DeepEval suites

# Integration tests against a running backend (what CI runs):
API_BASE_URL=http://127.0.0.1:8000 INTERNAL_API_SECRET=<secret> pytest backend/tests/test_api_integration.py -v
```

The integration rate-limit test assumes the server runs with `RATE_LIMIT_PER_CLIENT_PER_HOUR=5` (as in CI).

Frontend: `cd frontend && npm run lint && npm run build`.

## Project layout

```
.
├── backend/                  FastAPI app (run from this folder)
│   ├── main.py               routes, auth (X-Internal-Api-Key), rate-limit wiring, field caps
│   ├── config.py             every env setting + the provider chain
│   ├── llm.py                OpenAI-compatible chat + fallback chain + provider cooldowns
│   ├── metrics.py            DeepEval: G-Eval, AnswerRelevancy, Faithfulness, judged via the chain
│   ├── rate_limit.py         in-memory per-client hourly + global daily limits, atomic batches
│   ├── rag.py · agents.py    Ask AI (cited RAG) and the QA agent catalog
│   ├── events.py             JSONL activity log (dashboard, history, audit)
│   ├── kb/                   parsers, recursive chunker, embedders, hybrid store
│   ├── data/                 server copies of the golden datasets
│   └── tests/                unit tests + live integration tests
├── frontend/                 Next.js 16 app; app/api/[...path] is the server-side proxy
├── data/                     golden datasets used by tests/ (kept identical to backend/data — a unit test enforces it)
├── tests/                    DeepEval suites (Priya: G-Eval · Rahul: RAG gate)
├── samples/                  demo documents to ingest
├── .github/workflows/        deepeval-ci · backend-integration · frontend-ci
└── render.yaml               Render blueprint for the backend
```

## Wiring in a real chatbot or RAG system

The suites use fixture `actual_output`s so they run with zero external dependencies. To gate a live system:

- `tests/test_insurance_chatbot.py`: replace `case["actual_output"]` with a call to your chatbot; keep `expected_output` / `retrieval_context` as ground truth.
- `tests/test_rag_technical_docs.py`: implement `get_rag_response()` with a `requests.post(...)` to your RAG endpoint.
- Or call the API directly: `POST /api/evaluate/rag` with `{query, context[], actual_output}` (the Automation page shows a ready-made curl command).

## Thresholds

Scores are in `[0, 1]`; a case passes when `score >= threshold`. G-Eval uses **0.7** (calibrated: start permissive, tighten to where good answers cluster); relevancy **0.8** and faithfulness **0.85** are production-tight because a hallucinated internal doc is a high-cost failure. Thresholds can be overridden per request from the UI, or globally via env (`INSURANCE_THRESHOLD`, `RELEVANCY_THRESHOLD`, `FAITHFULNESS_THRESHOLD`).

Judge scores can vary between runs, especially on smaller free models and when the fallback chain hands a metric to a different provider. That is why the golden cases are clear-cut, why every result reports which `judge` answered, and why the default rubric is written as explicit evaluation steps (one fewer LLM call than free-form criteria, and more stable scores).
