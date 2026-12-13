# Backend (FastAPI)

The API behind the QA Knowledge Platform: knowledge base, Ask AI, QA agents, and the DeepEval quality gates. For how it fits with the frontend, see [`../ARCHITECTURE.md`](../ARCHITECTURE.md). For hosting, see [`../DEPLOY.md`](../DEPLOY.md).

## Run

Run from **this folder**: modules import each other as top-level names (`import llm`, `from kb.store import …`).

```bash
pip install -r requirements.txt            # or, from the repo root: pip install -r requirements.txt (adds pytest)
uvicorn main:app --reload --port 8000
```

Settings come from environment variables. On startup, `config.py` loads `backend/.env` and then the repo-root `.env`, and real environment variables take precedence over both. Every setting with its default is listed in [`../.env.example`](../.env.example). At minimum, set one judge key (`GROQ_API_KEY`) and `INTERNAL_API_SECRET`.

At startup the log prints the active chain, e.g. `Judge chain: groq/openai/gpt-oss-120b -> groq-2/openai/gpt-oss-20b -> …`. DeepEval loads in a background thread, and `GET /health` reports `deepeval_loaded` once it is ready.

## Modules

| File | Responsibility |
|---|---|
| `main.py` | Routes, `X-Internal-Api-Key` check, client identity (`X-Client-IP` only when the key is valid), field caps, and error mapping: 429 with `Retry-After`, 502 when all providers failed, 503 when none is configured |
| `config.py` | Every env setting (frozen `Settings`), and the provider chain as `ProviderSpec`s |
| `llm.py` | OpenAI-compatible chat across the chain: per-provider cooldowns, `<think>` stripping, retry without `response_format` when a provider rejects it |
| `metrics.py` | DeepEval G-Eval, AnswerRelevancy and Faithfulness. `ChainJudge` wraps one provider; `_measure_with_fallback` walks the chain for each metric |
| `rate_limit.py` | Sliding-window per-client hourly and global daily limits. `check_and_record_many` reserves a whole batch at once |
| `rag.py` | Ask AI: retrieve, drop weak hits (< 15% of the best), answer with `[n]` citations, and return the exact context used |
| `agents.py` | The 8 QA agents (prompt templates; most can ground in the knowledge base) |
| `events.py` | Append-only JSONL activity log behind the dashboard, Run History and Audit Log |
| `kb/parsers.py` | Text extraction: PDF, DOCX, XLSX, CSV, JSON, Markdown, plain text and code |
| `kb/chunker.py` | Recursive splitting, measured in approximate tokens (`len/4`) |
| `kb/embeddings.py` | Embedders: NVIDIA, Gemini, and an offline hashing embedder (`local`) |
| `kb/store.py` | Documents, chunks, vectors and BM25; hybrid/dense/bm25 search; BM25-only fallback when the embedder fails |

`data/` holds the server's copies of the golden datasets. They must stay byte-identical to `../data/`, and a unit test fails if they drift. Runtime state (the KB index and `events.jsonl`) goes to `STORAGE_DIR`, which defaults to `storage/` and is gitignored. Delete that folder to start with an empty knowledge base.

## Adding things

- **A provider:** add a `ProviderSpec` to `_provider_chain()` in `config.py`. Its position in the list is its position in the chain. The provider must expose an OpenAI-compatible `/chat/completions`. Set `json_mode=False` if it rejects `response_format`.
- **An agent:** add an entry to the catalog in `agents.py`. The frontend reads `GET /api/agents`, so no UI change is needed.
- **A golden case:** add it to both `data/*.json` and `../data/*.json`, with an `expected_verdict`.
- **An LLM-costing route:** take `client: Client` (the auth dependency), call `limiter().check_and_record(client)` (or `check_and_record_many` for batches) before doing work, and cap every input field.

## Tests

```bash
# from the repo root
pytest backend/tests/test_unit.py -q                     # offline; fast
API_BASE_URL=http://127.0.0.1:8000 INTERNAL_API_SECRET=<secret> \
  pytest backend/tests/test_api_integration.py -v        # against a running server
```

The unit tests use a temporary store, the local embedder, and a patched secret, so they need no keys or network. The integration tests are skipped unless `API_BASE_URL` is set. They call the real judge chain and expect the server to run with `RATE_LIMIT_PER_CLIENT_PER_HOUR=5`.
