# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A QA knowledge platform. A Next.js 16 frontend (`frontend/`) sits in front of a FastAPI backend (`backend/`). The backend provides knowledge-base ingest and hybrid search, cited RAG answers ("Ask AI"), eight QA agents, and DeepEval quality gates: a G-Eval insurance rubric, plus AnswerRelevancy and Faithfulness for RAG. `tests/` holds the DeepEval pytest suites. They import `backend/metrics.py` directly, so the UI, the API and CI grade with the same code.

`README (1).md` is the original reference README this project was modeled on. It describes a different upstream repo: don't treat it as docs for this code, and don't edit it. The root `test_deepeval.py` is the user's scratch file, not part of the suites.

## Commands

The machine is Windows. Use `venv\Scripts\activate` (or call `venv/Scripts/python` directly from Git Bash). The venv lives at the repo root.

```bash
pip install -r requirements.txt                         # root file = backend deps + pytest + requests

# Backend: must run from backend/ (modules import each other as top-level names)
cd backend && ../venv/Scripts/python -m uvicorn main:app --reload --port 8000

# Frontend
cd frontend && npm run dev        # http://localhost:3000
cd frontend && npm run lint && npx tsc --noEmit && npm run build

# Tests (from repo root; pytest.ini sets testpaths = backend/tests tests)
pytest backend/tests/test_unit.py -q                     # 22 offline tests, no keys needed
pytest tests -v -s                                       # DeepEval suites, real judge calls
pytest tests/test_rag_technical_docs.py -k mtls-config-hallucinated -s   # one case (ids are the dataset ids)
API_BASE_URL=http://127.0.0.1:8000 INTERNAL_API_SECRET=<secret> pytest backend/tests/test_api_integration.py -v
```

The integration tests are skipped without `API_BASE_URL`. Their rate-limit test assumes the server was started with `RATE_LIMIT_PER_CLIENT_PER_HOUR=5`. Run them against a separate server (other port, `STORAGE_DIR` in a temp dir) so the dev knowledge base isn't touched.

The DeepEval suites and integration tests spend real provider quota and are slow on this machine. Importing deepeval alone takes 10–40 s. Prefer the unit tests for fast feedback.

## Secrets

Real keys live only in the root `.env` (backend) and `frontend/.env.local` (`BACKEND_URL`, `INTERNAL_API_SECRET`). Both are gitignored. `.env.example` and `frontend/.env.example` are the templates: when adding a setting, add it there. Never put key values in docs, tests or code.

## Architecture: what spans several files

- **Request path.** The browser calls only the same-origin `/api/*`, handled by `frontend/app/api/[...path]/route.ts`. The proxy adds `X-Internal-Api-Key` and `X-Client-IP` and forwards to FastAPI. The backend checks the key on POST/DELETE and trusts `X-Client-IP` only when the key is valid. Every LLM-costing route calls `limiter().check_and_record(client)`; batch routes use `check_and_record_many(client, n)`, which reserves quota for the whole batch or rejects it. Field-length caps are the `MAX_*` constants in `main.py`.
- **Provider chain.** `config.py` (`_provider_chain()`) and `llm.py`. Order: Groq → Groq 2nd model → Gemini → Gemini 2nd model → NVIDIA → NVIDIA 2nd key → Cohere → Mistral. A link exists only if its key is set. Every provider is reached through the `openai` client with `max_retries=0`: the chain is the retry strategy. A 429 or 503 puts a provider in cooldown (`_cool_down`), and `chain()` returns ready providers first, then cooling ones. Generation (`llm.chat`) and judging (`metrics._measure_with_fallback`) both walk this chain. Each metric falls back on its own, and every result reports `judge` / `provider`.
- **DeepEval** is imported lazily (`metrics.deepeval_ns()`) and warmed up in a background thread at startup. This uses the deepeval 4.x API: `SingleTurnParams` (formerly `LLMTestCaseParams`) and custom judges via `DeepEvalBaseLLM` (`ChainJudge`). Metrics run with `async_mode=False`. Faithfulness uses `penalize_ambiguous_claims=True`. Without it, the invented `MESH_TLS_MODE` answer scores 1.0 and the RAG gate stops catching it.
- **Knowledge base** (`backend/kb/`). Parse → recursive chunk (500/100 approx tokens) → embed (1024-d) → `store.py` (meta.json + vectors.npy in `STORAGE_DIR`, BM25 in memory). Search is `α·minmax(cosine) + (1-α)·minmax(BM25)`. If the embedder fails, search degrades to BM25-only (`degraded: true`). Embeddings never fall back per call, because one index must stay in one vector space. A changed embedder id triggers a background re-embed. `rag.relevant()` drops hits under 15% of the best score; Ask AI and grounded agents both use it.
- **Event log.** `events.py` (JSONL in `STORAGE_DIR`) feeds the dashboard, Run History and Audit Log. New actions should `add` an event.

## Datasets and the "expected failure" semantics

- `data/golden_dataset.json` and `data/rag_dataset.json` are used by `tests/`. `backend/data/` holds the server's copies, used by the batch endpoints and `GET /api/*-dataset`. They must stay **byte-identical**: edit both, or a unit test fails.
- Every case has an `expected_verdict`. Several cases are planted regressions that the gate must FAIL: deductible $500→$5,000, an invented exclusion, collision/comprehensive confusion, a hallucinated mTLS flag, an off-topic answer. A test passes when the verdict **matches** `expected_verdict`. Never "fix" a planted case or loosen a threshold (0.7 G-Eval, 0.8 relevancy, 0.85 faithfulness) to turn something green.
- A case the judge couldn't score (every provider failed) gets a top-level `error` and never counts toward `matches_expected` (`main._rag_case`, `main._insurance_case`, `metrics.run_rag_check`). An unjudged metric also has `success: false`, so dropping that guard lets a provider outage "match" every expected-fail case and turn the gate green.
- Judge scores vary between runs and between providers. Don't calibrate from a single run.

## Frontend conventions (Next.js 16)

Read `frontend/AGENTS.md`. This Next.js version has breaking changes, and its docs are in `frontend/node_modules/next/dist/docs/`. Check those docs before using any Next API.
- `cacheComponents` is on, so `useSearchParams()` must be inside `<Suspense>`, and visited routes stay mounted under `<Activity>`.
- ESLint enforces `react-hooks/set-state-in-effect`. Reset state on URL change by remounting with `key` (see `app/search`, `app/ai`) or derive it during render. Don't call `setState` in an effect.
- Theme colors are CSS variables in `app/globals.css`, exposed as Tailwind colors (`bg-panel`, `text-muted`, `text-accent`, `bg-ok-soft`, …). Model output renders through `components/Markdown.tsx` with raw HTML disabled. Keep it disabled.
- `RouteContext` and `LayoutProps` types are generated by `next typegen`.

## Docs

`README.md`, `ARCHITECTURE.md`, `DEPLOY.md`, `overview.html` (static, open in a browser), `backend/README.md` and `frontend/README.md` repeat several facts: the chain order and default models, thresholds, case counts and expected verdicts, test counts (22 unit / 10 integration / 8 DeepEval), and the three CI workflows (`deepeval-ci.yml`, `backend-integration.yml`, `frontend-ci.yml`). When one of these changes, update every doc that mentions it.
