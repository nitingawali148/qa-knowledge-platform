"""QA Knowledge Platform API.

Run from this directory:  uvicorn main:app --reload --port 8000

Every POST/DELETE requires X-Internal-Api-Key when INTERNAL_API_SECRET is set
(the Next.js proxy adds it; browsers never call this API directly). Every
judge/LLM-costing route is rate limited per client (X-Client-IP, trusted only
when the internal key checks out) and globally.
"""

from __future__ import annotations

import hmac
import json
import logging
import threading
import time
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import agents
import llm
import metrics
import rag
from config import settings
from events import EventLog
from kb.parsers import SUPPORTED_EXTENSIONS, UnsupportedFile, extension_of
from kb.store import KnowledgeBase
from rate_limit import RateLimiter, RateLimitExceeded

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("qa.api")

# Field-length caps bound the cost of any single call, independent of rate limiting.
MAX_SHORT = 6000
MAX_CONTEXT_ITEM = 6000
MAX_CONTEXT_ITEMS = 12
MAX_STEPS = 12
MAX_QUERY = 1000
MAX_AGENT_INPUT = 12000

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    state["kb"] = KnowledgeBase(settings.storage_dir / "kb")
    state["events"] = EventLog(settings.storage_dir / "events.jsonl")
    state["limiter"] = RateLimiter(settings.rate_limit_per_client_per_hour, settings.rate_limit_global_daily)
    threading.Thread(target=metrics.warm_up, daemon=True).start()
    if not settings.internal_api_secret:
        log.warning("INTERNAL_API_SECRET is not set: POST routes are open (fine for local dev only)")
    log.info("Judge chain: %s", " -> ".join(p.display for p in settings.active_providers) or "(none)")
    log.info("Embeddings: %s", state["kb"].embedder.label)
    yield


app = FastAPI(title="QA Knowledge Platform API", version="1.0.0", lifespan=lifespan)


def kb() -> KnowledgeBase:
    return state["kb"]


def events() -> EventLog:
    return state["events"]


def limiter() -> RateLimiter:
    return state["limiter"]


# ---------------------------------------------------------------- security ---
def _key_ok(request: Request) -> bool:
    secret = settings.internal_api_secret
    if not secret:
        return True
    given = request.headers.get("x-internal-api-key", "")
    return hmac.compare_digest(given.encode(), secret.encode())


def client_key(request: Request) -> str:
    """The visitor identity used for rate limiting.

    X-Client-IP is only trusted from a caller that proved it is our proxy;
    otherwise the socket address is used, so it can't be spoofed to dodge limits.
    """
    forwarded = request.headers.get("x-client-ip", "").strip()
    if forwarded and _key_ok(request):
        return forwarded[:100]
    return request.client.host if request.client else "unknown"


def guard(request: Request) -> str:
    if not _key_ok(request):
        raise HTTPException(status_code=401, detail="Missing or invalid X-Internal-Api-Key")
    return client_key(request)


Client = Annotated[str, Depends(guard)]


@app.exception_handler(RateLimitExceeded)
async def _rate_limited(_: Request, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={"detail": str(exc)},
                        headers={"Retry-After": str(exc.retry_after_s)})


@app.exception_handler(llm.AllProvidersFailed)
async def _providers_failed(_: Request, exc: llm.AllProvidersFailed):
    return JSONResponse(status_code=502, content={"detail": "Every judge/LLM provider failed.", "errors": exc.errors})


@app.exception_handler(llm.NoProvidersConfigured)
async def _no_providers(_: Request, exc: llm.NoProvidersConfigured):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


# ------------------------------------------------------------------ models ---
ContextItem = Annotated[str, Field(min_length=1, max_length=MAX_CONTEXT_ITEM)]
Step = Annotated[str, Field(max_length=1000)]


class InsuranceEvalRequest(BaseModel):
    input: str = Field(min_length=1, max_length=MAX_SHORT)
    actual_output: str = Field(min_length=1, max_length=MAX_SHORT)
    expected_output: str | None = Field(None, max_length=MAX_SHORT)
    retrieval_context: list[ContextItem] = Field(default_factory=list, max_length=MAX_CONTEXT_ITEMS)
    criteria: str | None = Field(None, max_length=MAX_SHORT)
    evaluation_steps: list[Step] | None = Field(None, max_length=MAX_STEPS)
    threshold: float | None = Field(None, ge=0, le=1)
    case_id: str | None = Field(None, max_length=100)


class RagEvalRequest(BaseModel):
    query: str = Field(min_length=1, max_length=MAX_SHORT)
    context: list[ContextItem] = Field(min_length=1, max_length=MAX_CONTEXT_ITEMS)
    actual_output: str = Field(min_length=1, max_length=MAX_SHORT)
    relevancy_threshold: float | None = Field(None, ge=0, le=1)
    faithfulness_threshold: float | None = Field(None, ge=0, le=1)
    case_id: str | None = Field(None, max_length=100)
    source: Literal["automation", "explorer", "api"] = "api"


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=MAX_QUERY)
    top_k: int = Field(8, ge=1, le=25)
    mode: Literal["hybrid", "dense", "bm25"] = "hybrid"
    doc_ids: list[str] | None = Field(None, max_length=200)
    file_types: list[str] | None = Field(None, max_length=30)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUERY)
    top_k: int = Field(5, ge=1, le=10)
    doc_ids: list[str] | None = Field(None, max_length=200)


class AgentRunRequest(BaseModel):
    input: str = Field(min_length=1, max_length=MAX_AGENT_INPUT)
    use_kb: bool | None = None


# ---------------------------------------------------------------- datasets ---
def load_dataset(name: str) -> list[dict]:
    """Read fresh on every call (no caching), so the JSON stays hand-editable."""
    with open(settings.data_dir / name, encoding="utf-8") as f:
        return json.load(f)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "deepeval_loaded": metrics._de is not None,
        "providers": len(settings.active_providers),
        "embedder": kb().embedder.id,
    }


@app.get("/api/golden-dataset")
def golden_dataset():
    return load_dataset("golden_dataset.json")


@app.get("/api/rag-dataset")
def rag_dataset():
    return load_dataset("rag_dataset.json")


# -------------------------------------------------------------- evaluation ---
@app.post("/api/evaluate/insurance")
def evaluate_insurance(body: InsuranceEvalRequest, client: Client):
    limiter().check_and_record(client)
    result = metrics.run_insurance_geval(
        input=body.input, actual_output=body.actual_output, expected_output=body.expected_output,
        retrieval_context=body.retrieval_context, criteria=body.criteria,
        evaluation_steps=body.evaluation_steps, threshold=body.threshold,
    )
    events().add("eval.insurance", f"G-Eval {'PASS' if result['success'] else 'FAIL'} "
                 f"({result['score']:.2f}) - {body.case_id or body.input[:60]}",
                 success=result["success"], score=result["score"], case_id=body.case_id, judge=result["judge"])
    return result


def _insurance_case(case: dict) -> dict:
    r = metrics.run_insurance_geval(
        input=case["input"], actual_output=case["actual_output"], expected_output=case.get("expected_output"),
        retrieval_context=case.get("retrieval_context") or [],
    )
    expected_pass = case.get("expected_verdict", "pass") == "pass"
    return {"id": case["id"], "category": case.get("category"), "input": case["input"],
            "expected_verdict": case.get("expected_verdict", "pass"),
            "matches_expected": not r.get("error") and r["success"] == expected_pass, **r}


def _summarize(kind: str, results: list[dict], started: float) -> dict:
    total = len(results)
    errors = sum(1 for r in results if r.get("error"))
    passed = sum(1 for r in results if r.get("success"))
    matched = sum(1 for r in results if r.get("matches_expected"))
    summary = {
        "suite": kind, "total": total, "passed": passed, "failed": total - passed - errors, "errors": errors,
        "matched_expected": matched, "all_matched": matched == total and total > 0,
        "duration_ms": int((time.perf_counter() - started) * 1000), "results": results,
    }
    events().add(f"batch.{kind}", f"{kind.capitalize()} suite: {passed}/{total} passed, "
                 f"{matched}/{total} verdicts as expected", success=summary["all_matched"],
                 total=total, passed=passed, matched=matched)
    return summary


@app.post("/api/evaluate/insurance/batch")
def evaluate_insurance_batch(client: Client):
    cases = load_dataset("golden_dataset.json")
    limiter().check_and_record_many(client, len(cases))
    started = time.perf_counter()
    return _summarize("insurance", metrics.run_suite(cases, _insurance_case), started)


@app.post("/api/evaluate/rag")
def evaluate_rag(body: RagEvalRequest, client: Client):
    limiter().check_and_record(client)
    result = metrics.run_rag_check(
        query=body.query, context=body.context, actual_output=body.actual_output,
        relevancy_threshold=body.relevancy_threshold, faithfulness_threshold=body.faithfulness_threshold,
    )
    rel, faith = result["relevancy"], result["faithfulness"]
    verdict = "ERROR" if result.get("error") else "PASS" if result["success"] else "FAIL"
    events().add("eval.rag", f"RAG check {verdict} "
                 f"(rel {rel.get('score')}, faith {faith.get('score')}) - {body.case_id or body.query[:60]}",
                 success=result["success"], case_id=body.case_id, source=body.source)
    return result


def _rag_case(case: dict) -> dict:
    r = metrics.run_rag_check(query=case["query"], context=case["context"], actual_output=case["actual_output"])
    expected_pass = case.get("expected_verdict", "pass") == "pass"
    # An unjudged case has no verdict, so it can never match an expected one.
    return {"id": case["id"], "query": case["query"], "expected_verdict": case.get("expected_verdict", "pass"),
            "matches_expected": not r.get("error") and r["success"] == expected_pass, **r}


@app.post("/api/evaluate/rag/batch")
def evaluate_rag_batch(client: Client):
    cases = load_dataset("rag_dataset.json")
    limiter().check_and_record_many(client, len(cases))
    started = time.perf_counter()
    return _summarize("rag", metrics.run_suite(cases, _rag_case), started)


@app.get("/api/history")
def history(limit: int = 100):
    return events().recent(min(limit, 500), {"eval.insurance", "eval.rag", "batch.insurance", "batch.rag"})


@app.get("/api/activity")
def activity(limit: int = 100):
    return events().recent(min(limit, 500))


# ---------------------------------------------------------- knowledge base ---
@app.post("/api/kb/ingest")
def ingest(client: Client, files: list[UploadFile] = File(...)):
    if len(files) > settings.max_files_per_upload:
        raise HTTPException(400, f"At most {settings.max_files_per_upload} files per upload")
    limiter().check_and_record_many(client, len(files))
    max_bytes = settings.max_upload_mb * 1024 * 1024
    results = []
    for f in files:
        name = (f.filename or "upload").split("/")[-1].split("\\")[-1][:200]
        try:
            if extension_of(name) not in SUPPORTED_EXTENSIONS:
                raise UnsupportedFile(f"Unsupported file type. Supported: {', '.join(SUPPORTED_EXTENSIONS)}")
            data = f.file.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError(f"File is larger than {settings.max_upload_mb} MB")
            doc = kb().ingest(name, data)
            events().add("ingest", f"Ingested {name} ({doc['n_chunks']} chunks)", doc_id=doc["id"])
            results.append({"filename": name, "ok": True, "document": doc})
        except (UnsupportedFile, ValueError) as e:
            results.append({"filename": name, "ok": False, "error": str(e)})
        except Exception as e:  # noqa: BLE001 - e.g. embedding provider down
            log.exception("ingest failed for %s", name)
            results.append({"filename": name, "ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"})
    return {"results": results, "stats": kb().stats()}


@app.get("/api/kb/documents")
def documents():
    return {"documents": kb().list_documents(), "stats": kb().stats()}


@app.get("/api/kb/documents/{doc_id}/chunks")
def document_chunks(doc_id: str):
    chunks = kb().get_chunks(doc_id)
    if not chunks and doc_id not in kb().documents:
        raise HTTPException(404, "Document not found")
    return {"chunks": chunks}


@app.delete("/api/kb/documents/{doc_id}")
def delete_document(doc_id: str, _: Client):
    name = kb().documents.get(doc_id, {}).get("filename", doc_id)
    if not kb().delete(doc_id):
        raise HTTPException(404, "Document not found")
    events().add("delete", f"Deleted {name}", doc_id=doc_id)
    return {"deleted": doc_id, "stats": kb().stats()}


@app.post("/api/kb/search")
def search(body: SearchRequest, _: Client):
    return kb().search(body.query, top_k=body.top_k, doc_ids=body.doc_ids,
                       file_types=body.file_types, mode=body.mode)


@app.post("/api/kb/ask")
def ask(body: AskRequest, client: Client):
    limiter().check_and_record(client)
    result = rag.ask(kb(), body.question, top_k=body.top_k, doc_ids=body.doc_ids)
    events().add("ask", f"Ask AI: {body.question[:80]}", provider=result.get("provider"),
                 sources=len(result["sources"]))
    return result


# ------------------------------------------------------------------ agents ---
@app.get("/api/agents")
def list_agents():
    return agents.catalog()


@app.post("/api/agents/{agent_id}/run")
def run_agent(agent_id: str, body: AgentRunRequest, client: Client):
    agent = agents.get(agent_id)
    if not agent:
        raise HTTPException(404, "Unknown agent")
    limiter().check_and_record(client)
    result = agents.run(kb(), agent_id, body.input, use_kb=body.use_kb)
    events().add("agent", f"{agent['name']}: {body.input[:70]}", agent=agent_id, provider=result["provider"])
    return result


# --------------------------------------------------------- config/dashboard ---
@app.get("/api/config")
def config(request: Request):
    return {
        "providers": [
            {"key": p.key, "label": p.label, "model": p.model, "configured": p.configured,
             "cooling_down_s": int(llm.cooldown_remaining(p)) if p.configured else 0}
            for p in settings.providers
        ],
        "embeddings": {"label": kb().embedder.label, "id": kb().embedder.id, "dim": kb().embedder.dim},
        "vector_db": "Local (NumPy dense + BM25 hybrid)",
        "chunking": {"size_tokens": settings.chunk_size_tokens, "overlap_tokens": settings.chunk_overlap_tokens,
                     "strategy": "recursive"},
        "hybrid_alpha": settings.hybrid_alpha,
        "thresholds": {"insurance": settings.insurance_threshold, "relevancy": settings.relevancy_threshold,
                       "faithfulness": settings.faithfulness_threshold},
        "default_insurance_steps": metrics.DEFAULT_INSURANCE_STEPS,
        "supported_extensions": SUPPORTED_EXTENSIONS,
        "max_upload_mb": settings.max_upload_mb,
        "rate_limit": limiter().remaining(client_key(request)),
        "auth_enabled": bool(settings.internal_api_secret),
    }


@app.get("/api/dashboard")
def dashboard():
    return {
        "kb": kb().stats(),
        "activity": events().counts(),
        "recent": events().recent(12),
        "providers": [p.display for p in settings.active_providers],
    }
