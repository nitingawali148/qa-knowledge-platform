# Architecture

How the QA Knowledge Platform fits together. For setup see [`README.md`](README.md); for hosting see [`DEPLOY.md`](DEPLOY.md).

## System overview

```mermaid
flowchart LR
    Browser["Browser<br/>Next.js pages"] -->|same-origin /api/*| Proxy["Next.js route handler<br/>app/api/[...path]"]
    Proxy -->|"+ X-Internal-Api-Key<br/>+ X-Client-IP"| API["FastAPI<br/>backend/main.py"]

    API --> KB["Knowledge base<br/>kb/store.py<br/>dense + BM25"]
    API --> RAG["Ask AI<br/>rag.py"]
    API --> AG["QA agents<br/>agents.py"]
    API --> MET["DeepEval metrics<br/>metrics.py"]
    RAG --> KB
    AG --> KB
    KB --> EMB["Embedder<br/>NVIDIA / Gemini / local"]
    RAG --> LLM["Provider chain<br/>llm.py"]
    AG --> LLM
    MET --> LLM

    Tests["pytest suites<br/>tests/*.py"] --> MET
    CI["GitHub Actions"] --> Tests
    CI --> API
```

One backend serves two jobs that share the same LLM plumbing:

1. **Knowledge platform**: ingest → chunk → embed → hybrid search → cited answers and agent output.
2. **Quality gates**: DeepEval metrics that grade answers, both the golden datasets' fixture answers and the platform's own live answers ("Verify with DeepEval" in the Explorer).

The local pytest suites import `backend/metrics.py` directly, so the UI, the API and CI all run the *same* metric code against the *same* judge chain.

## Request lifecycle

```mermaid
sequenceDiagram
    participant Browser
    participant Proxy as Next.js /api/* route
    participant API as FastAPI
    participant RL as rate_limit.py
    participant M as metrics.py
    participant Chain as llm.py chain

    Browser->>Proxy: POST /api/evaluate/rag (same-origin, no secrets)
    Proxy->>API: POST + X-Internal-Api-Key + X-Client-IP
    API->>API: verify key (401 if wrong) · validate field caps (422)
    API->>RL: check_and_record(client)
    alt over quota
        RL-->>Browser: 429 + Retry-After
    else within quota
        par relevancy and faithfulness in parallel
            M->>Chain: AnswerRelevancy via first ready provider
        and
            M->>Chain: Faithfulness via first ready provider
        end
        Note over Chain: a provider that errors is skipped;<br/>429/503 also puts it in cooldown
        M-->>API: {success, relevancy{score, reason, judge}, faithfulness{...}}
        API->>API: append to events.jsonl
        API-->>Browser: 200 JSON
    end
```

**Why the browser never talks to the backend**: the proxy runs server-side, so `INTERNAL_API_SECRET` and every provider key live only in server environment variables. The proxy also forwards the visitor's real IP as `X-Client-IP`, without which every visitor would share the proxy's IP for rate limiting. The backend trusts `X-Client-IP` only when the internal key is valid, so the header can't be spoofed to dodge limits.

## The provider chain (`llm.py`, `config.py`)

Every provider speaks the OpenAI chat-completions protocol (Groq, Gemini's `/openai` endpoint, NVIDIA NIM, Cohere's compatibility API, Mistral), so one `openai` client class covers all of them. No LiteLLM is needed.

```
Groq  openai/gpt-oss-120b      (primary)
  → Groq  openai/gpt-oss-20b    Groq meters tokens per model: a 2nd model is a separate daily bucket
    → Gemini  gemini-3.8-flash
      → Gemini  gemini-3.5-flash-lite   Gemini quotas are per model name too
        → NVIDIA  nemotron-3.5-lightning (key 1)
          → NVIDIA  same model (key 2)   a 2nd key is a 2nd quota
            → Cohere → Mistral        optional
```

- A link exists only if its key is set. With only `GROQ_API_KEY`, the "chain" is a single provider.
- **Cooldowns**: a `429` or `503` puts that provider in cooldown for the time it reports ("try again in 3m0.5s" or `Retry-After`), capped at 15 minutes. Cooled-down links move to the end of the chain rather than being dropped, so a stale cooldown can never fail a request outright. Without this, an exhausted provider cost one wasted call (and up to ~20 s on a 503) *per metric*.
- `max_retries=0` on the client: the chain *is* the retry strategy.
- Every result carries `judge` (or `provider` for generation): `"primary"` or e.g. `"gemini-2/gemini-3.5-flash-lite (fallback)"`.
- Reasoning models' `<think>…</think>` blocks are stripped from output.
- An empty reply, or a model stuck in a loop (one character repeated 300+ times, seen as a table separator of thousands of `-`), raises inside `llm.complete`, so the chain moves to the next link.

**DeepEval integration** (`metrics.py`): `ChainJudge` subclasses DeepEval's `DeepEvalBaseLLM` for one provider spec. `generate(prompt, schema)` asks for JSON mode where the provider supports it, extracts the first JSON object, and validates it into DeepEval's pydantic schema. Any failure raises, which moves *that metric* to the next link. DeepEval is imported lazily (it takes 10–40 s to import on a cold machine) and warmed up in a background thread at startup, so knowledge-base routes are available immediately. Metrics run with `async_mode=False` in FastAPI's thread pool; a RAG check runs its two metrics in parallel threads; batch suites use `BATCH_CONCURRENCY` workers.

## Knowledge base (`kb/`)

```mermaid
flowchart LR
    F["Upload<br/>(≤ 20 files, ≤ 10 MB each)"] --> P["parsers.py<br/>PDF · DOCX · XLSX · CSV · JSON · text/code"]
    P --> C["chunker.py<br/>recursive split<br/>500 tok · 100 overlap"]
    C --> E["embeddings.py<br/>passage vectors, 1024d"]
    E --> S["store.py<br/>meta.json + vectors.npy<br/>+ in-memory BM25"]
```

- **Chunking**: LangChain-style recursive splitting (paragraphs → lines → sentences → words) sized in approximate tokens (`len/4`), with overlap that starts on a word boundary.
- **Embeddings**: `EMBEDDING_PROVIDER=auto` picks NVIDIA (`nemotron-3.5-embed-1b`, `dimensions=1024`, `input_type` passage/query), then Gemini (`gemini-embedding-001`, `outputDimensionality=1024`), then an offline signed feature-hashing embedder. Unlike the judge chain, **embeddings never fall back per call**: one index must live in one vector space. The store records the embedder id and re-embeds everything in the background if it changes.
- **Hybrid search**: `hybrid = α·minmax(dense cosine) + (1-α)·minmax(BM25)`, with `α = HYBRID_ALPHA` (0.6). If the query can't be embedded (provider down), search returns BM25-only results with `degraded: true` instead of failing. Filters: document ids and file types; modes: hybrid / dense / bm25.
- **Ask AI** (`rag.py`): retrieves top-k, drops chunks scoring under 15% of the best hit, and prompts the LLM to answer only from numbered sources with `[n]` citations. The response includes the exact `context` strings used, so the UI can POST `{query, context, answer}` to `/api/evaluate/rag` to grade the platform's own answer.
- **Agents** (`agents.py`): a catalog of prompt templates. Grounded agents retrieve and cite knowledge-base excerpts the same way.
- **Re-ingesting identical bytes** replaces the earlier copy (matched by SHA-256).

## Batch / regression-suite endpoints

`POST /api/evaluate/insurance/batch` and `POST /api/evaluate/rag/batch` evaluate every case in the server's own dataset. They call `check_and_record_many(client, n)`, which reserves quota for **all n cases before running any**, atomically. A batch either runs to completion or is rejected with *"this needs N evaluation(s), you have M left"*, never a partial run that burns quota for nothing. Batches only evaluate the server's fixed datasets (never caller-supplied cases), which keeps their cost known.

Each suite result reports `passed` (cases the metric passed) and `matched_expected` (cases whose verdict equals `expected_verdict`). `all_matched` is the gate: it is what CI and the UI's "GATE OK / CI GREEN" badge mean.

A case whose metric could not be judged (every provider failed) carries a top-level `error`, is counted in `errors`, and never counts toward `matched_expected`. Without that rule an unjudged metric reads as `success: false`, which "matches" every expected-fail case, and a provider outage would turn the gate green.

## Security model

- **No secret reaches the browser.** Provider keys and `INTERNAL_API_SECRET` are server-side env vars only; the frontend has no `NEXT_PUBLIC_*` secrets.
- **`X-Internal-Api-Key`** gates every POST/DELETE on the backend (constant-time comparison). If `INTERNAL_API_SECRET` is unset the backend logs a warning and stays open, which is acceptable for local dev only.
- **Rate limiting** (`rate_limit.py`): sliding 1-hour per-client and 24-hour global windows, applied to every LLM-costing route (evaluations, Ask AI, agents, ingest per file). It is in-memory: it resets on redeploy and isn't shared across instances.
- **Field-length caps** (`MAX_SHORT`, `MAX_CONTEXT_ITEM`, `MAX_CONTEXT_ITEMS`, `MAX_QUERY`, `MAX_AGENT_INPUT` in `main.py`) bound the cost of any single call.
- **Uploads**: extension allow-list, size cap, filename stripped of any path, files parsed in memory and never executed.
- **Model output** is rendered as Markdown with raw HTML disabled; literal `<br>` in tables is converted to line breaks by a React component, not by enabling HTML.
- DeepEval telemetry is disabled (`DEEPEVAL_TELEMETRY_OPT_OUT=YES`, set in `config.py`).

## Data model

`data/golden_dataset.json` (and its server copy `backend/data/golden_dataset.json`): insurance cases for G-Eval.
```
{ id, category, input, retrieval_context: [string], expected_output, actual_output,
  expected_verdict: "pass" | "fail", notes? }
```

`data/rag_dataset.json` (+ server copy): RAG-gate cases for AnswerRelevancy + Faithfulness.
```
{ id, query, context: [string], actual_output, expected_verdict: "pass" | "fail" }
```

Both are loaded fresh on every batch call and exposed via `GET /api/golden-dataset` and `GET /api/rag-dataset`, so the frontend never hardcodes case content. A unit test fails if the two copies drift.

Runtime state lives in `STORAGE_DIR` (default `backend/storage/`, gitignored):
- `kb/meta.json`: `{embedder_id, documents[], chunks[]}`
- `kb/vectors.npy`: float32 matrix, one L2-normalised row per chunk, in chunk order
- `events.jsonl`: append-only activity log (evaluations, suite runs, asks, agent runs, ingests, deletes) feeding the dashboard, Run History and Audit Log

## API surface

| Method | Path | Costs quota | Notes |
|---|---|---|---|
| GET | `/health` | — | `deepeval_loaded`, provider count, embedder |
| GET | `/api/config`, `/api/dashboard` | — | settings, chain, your remaining quota; KPIs |
| GET | `/api/golden-dataset`, `/api/rag-dataset` | — | |
| POST | `/api/evaluate/insurance` | 1 | G-Eval; optional `evaluation_steps`/`criteria`/`threshold` |
| POST | `/api/evaluate/insurance/batch` | n | whole golden dataset, atomic |
| POST | `/api/evaluate/rag` | 1 | relevancy + faithfulness |
| POST | `/api/evaluate/rag/batch` | n | whole RAG dataset, atomic |
| POST | `/api/kb/ingest` | 1/file | multipart `files` |
| GET | `/api/kb/documents`, `/api/kb/documents/{id}/chunks` | — | |
| DELETE | `/api/kb/documents/{id}` | — | |
| POST | `/api/kb/search` | — | `{query, top_k, mode, doc_ids?, file_types?}` |
| POST | `/api/kb/ask` | 1 | cited RAG answer + context |
| GET | `/api/agents` · POST `/api/agents/{id}/run` | 1 | `{input, use_kb?}` |
| GET | `/api/history`, `/api/activity` | — | event log views |

## CI pipelines

| Workflow | What it tests | Trigger |
|---|---|---|
| `deepeval-ci.yml` | offline unit tests, then the DeepEval suites in `tests/` with the real judge chain | every PR, nightly, manual |
| `backend-integration.yml` | starts `uvicorn` and runs `backend/tests/test_api_integration.py`: auth, field caps, atomic batch 429, both regression suites through the API, KB ingest/search | PRs touching `backend/**` or `data/**`, nightly, manual |
| `frontend-ci.yml` | `npm ci`, lint, production build | PRs touching `frontend/**` |

CI uses `EMBEDDING_PROVIDER=local`, so only the judge keys (`GROQ_API_KEY`, optionally `GEMINI_API_KEY`, `NVIDIA_API_KEY`, `NVIDIA_API_KEY_2`) are needed as repository secrets.
