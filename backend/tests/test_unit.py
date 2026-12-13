"""Fast, offline unit tests: no API keys, no network, no judge LLM.

Run: pytest backend/tests/test_unit.py
"""

from __future__ import annotations

import dataclasses
import io
import json
from pathlib import Path

import pytest

from kb.chunker import approx_tokens, chunk_text
from kb.embeddings import LocalHashEmbedder
from kb.parsers import UnsupportedFile, extract_text
from kb.store import BM25, KnowledgeBase, tokenize
from rate_limit import RateLimiter, RateLimitExceeded

ROOT = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------ chunker ---
def test_short_text_is_one_chunk():
    assert chunk_text("hello world", 500, 100) == ["hello world"]


def test_chunks_respect_size_and_overlap():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 120 for i in range(30))
    chunks = chunk_text(text, chunk_size_tokens=200, overlap_tokens=40)
    assert len(chunks) > 5
    assert all(approx_tokens(c) <= 200 for c in chunks)
    # consecutive chunks share text (overlap)
    assert any(chunks[i][-60:].split()[-1] in chunks[i + 1][:400] for i in range(len(chunks) - 1))


def test_empty_text_has_no_chunks():
    assert chunk_text("   \n  ", 500, 100) == []


# --------------------------------------------------------------------- bm25 ---
def test_bm25_ranks_matching_doc_first():
    docs = [tokenize("collision deductible is 1000 dollars"), tokenize("mtls strict peer authentication"),
            tokenize("glass repair has no deductible")]
    scores = BM25(docs).scores(tokenize("mTLS strict mode"))
    assert scores.argmax() == 1
    assert scores[0] == 0


# ---------------------------------------------------------------- kb store ---
@pytest.fixture()
def kb(tmp_path):
    return KnowledgeBase(tmp_path / "kb", LocalHashEmbedder(256))


def test_ingest_search_delete_roundtrip(kb, tmp_path):
    kb.ingest("policy.md", b"# Policy\nHitting a deer is covered under Comprehensive with a $500 deductible.")
    doc = kb.ingest("mesh.md", b"# Mesh\nSet spec.mtls.mode to STRICT in a PeerAuthentication named default.")
    assert kb.stats()["documents"] == 2

    hits = kb.search("PeerAuthentication STRICT", top_k=1)
    assert hits["results"][0]["filename"] == "mesh.md"
    assert hits["degraded"] is False

    filtered = kb.search("deductible", doc_ids=[doc["id"]])
    assert all(r["doc_id"] == doc["id"] for r in filtered["results"])

    # persisted: a fresh instance over the same folder sees the same data
    reloaded = KnowledgeBase(tmp_path / "kb", LocalHashEmbedder(256))
    assert reloaded.stats()["chunks"] == kb.stats()["chunks"]

    assert kb.delete(doc["id"]) is True
    assert kb.stats()["documents"] == 1
    assert len(kb.vectors) == len(kb.chunks)


def test_reingesting_identical_file_replaces_it(kb):
    kb.ingest("a.md", b"same bytes")
    second = kb.ingest("a-copy.md", b"same bytes")
    assert kb.stats()["documents"] == 1
    assert second["replaced"]


def test_search_degrades_to_bm25_when_embedder_fails(kb, monkeypatch):
    kb.ingest("t.md", b"retry storms need a circuit breaker")

    def boom(*a, **k):
        raise RuntimeError("embedding provider down")

    monkeypatch.setattr(kb.embedder, "embed", boom)
    hits = kb.search("circuit breaker")
    assert hits["degraded"] is True
    assert hits["results"][0]["filename"] == "t.md"


# ------------------------------------------------------------------ parsers ---
def test_parse_csv_and_json():
    assert "a | b" in extract_text("x.csv", b"a,b\n1,2\n")
    assert '"k": 1' in extract_text("x.json", b'{"k":1}')


def test_parse_docx_and_xlsx():
    import docx
    from openpyxl import Workbook

    d = docx.Document()
    d.add_paragraph("Login must lock after 5 failed attempts")
    buf = io.BytesIO()
    d.save(buf)
    assert "5 failed attempts" in extract_text("req.docx", buf.getvalue())

    wb = Workbook()
    wb.active.append(["TC-1", "Valid login"])
    buf = io.BytesIO()
    wb.save(buf)
    assert "TC-1 | Valid login" in extract_text("cases.xlsx", buf.getvalue())


def test_unsupported_extension():
    with pytest.raises(UnsupportedFile):
        extract_text("malware.exe", b"MZ")


# -------------------------------------------------------------- rate limit ---
class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_per_client_limit_and_isolation():
    rl = RateLimiter(per_client_per_hour=3, global_daily=100, clock=FakeClock())
    for _ in range(3):
        rl.check_and_record("a")
    with pytest.raises(RateLimitExceeded):
        rl.check_and_record("a")
    rl.check_and_record("b")  # other clients unaffected


def test_batch_is_atomic():
    rl = RateLimiter(per_client_per_hour=5, global_daily=100, clock=FakeClock())
    rl.check_and_record_many("a", 2)
    with pytest.raises(RateLimitExceeded, match="needs 4"):
        rl.check_and_record_many("a", 4)
    assert rl.remaining("a")["client_remaining"] == 3  # the rejected batch reserved nothing


def test_global_daily_cap_and_window_expiry():
    clock = FakeClock()
    rl = RateLimiter(per_client_per_hour=10, global_daily=4, clock=clock)
    rl.check_and_record_many("a", 2)
    rl.check_and_record_many("b", 2)
    with pytest.raises(RateLimitExceeded, match="Daily capacity"):
        rl.check_and_record("c")
    clock.t += 86400
    rl.check_and_record("c")


# ------------------------------------------------------------ llm helpers ---
def test_retry_after_parsing():
    import llm

    err = Exception("Rate limit reached ... Please try again in 3m0.576s. Need more tokens?")
    assert llm._retry_after_seconds(err, 60) == pytest.approx(180.576)
    assert llm._retry_after_seconds(Exception("nothing here"), 42) == 42


def test_judge_json_extraction():
    import metrics

    assert metrics._parse_json('```json\n{"score": 7, "reason": "ok",}\n```') == {"score": 7, "reason": "ok"}


# ----------------------------------------------------------------- datasets ---
@pytest.mark.parametrize("name", ["golden_dataset.json", "rag_dataset.json"])
def test_local_and_server_datasets_in_sync(name):
    local = json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))
    server = json.loads((ROOT / "backend" / "data" / name).read_text(encoding="utf-8"))
    assert local == server, f"data/{name} and backend/data/{name} have drifted; copy one over the other"
    assert all(c["expected_verdict"] in ("pass", "fail") for c in local)


# ----------------------------------------------------- API (no LLM calls) ---
@pytest.fixture()
def api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import main

    patched = dataclasses.replace(main.settings, internal_api_secret="s3cret", storage_dir=tmp_path)
    monkeypatch.setattr(main, "settings", patched)
    monkeypatch.setattr(main, "KnowledgeBase", lambda root: KnowledgeBase(root, LocalHashEmbedder(256)))
    monkeypatch.setattr(main.metrics, "warm_up", lambda: None)
    with TestClient(main.app) as client:
        yield client


KEY = {"X-Internal-Api-Key": "s3cret"}


def test_api_rejects_missing_and_wrong_key(api):
    body = {"query": "q", "context": ["c"], "actual_output": "a"}
    assert api.post("/api/evaluate/rag", json=body).status_code == 401
    assert api.post("/api/evaluate/rag", json=body, headers={"X-Internal-Api-Key": "nope"}).status_code == 401


def test_api_field_length_caps(api):
    body = {"input": "x" * 7000, "actual_output": "y"}
    assert api.post("/api/evaluate/insurance", json=body, headers=KEY).status_code == 422


def test_api_datasets_and_kb_flow(api):
    assert len(api.get("/api/golden-dataset").json()) == 4
    up = api.post("/api/kb/ingest", headers=KEY,
                  files=[("files", ("guide.md", b"Use getByRole locators, never XPath.", "text/markdown")),
                         ("files", ("bad.exe", b"MZ", "application/octet-stream"))])
    results = up.json()["results"]
    assert results[0]["ok"] and not results[1]["ok"]
    hits = api.post("/api/kb/search", headers=KEY, json={"query": "XPath locators"}).json()
    assert hits["results"][0]["filename"] == "guide.md"
    doc_id = results[0]["document"]["id"]
    assert api.delete(f"/api/kb/documents/{doc_id}", headers=KEY).status_code == 200
    assert api.get("/api/kb/documents").json()["stats"]["documents"] == 0


def test_unjudged_rag_case_is_an_error_not_an_expected_fail(api, monkeypatch):
    """A judge outage must turn the gate red, not let expected-fail cases 'match'."""
    import types

    import llm
    import main

    def fake_measure(build_metric, case):
        if build_metric.__name__ == "faith":
            raise llm.AllProvidersFailed(["groq: 429", "gemini: 503"])
        return {"score": 1.0, "threshold": 0.8, "success": True, "reason": "on topic", "judge": "primary"}

    fake_de = types.SimpleNamespace(LLMTestCase=lambda **kw: kw)
    monkeypatch.setattr(main.metrics, "deepeval_ns", lambda: fake_de)
    monkeypatch.setattr(main.metrics, "_measure_with_fallback", fake_measure)

    suite = api.post("/api/evaluate/rag/batch", headers=KEY).json()
    assert suite["errors"] == suite["total"] == 3
    assert suite["matched_expected"] == 0 and not suite["all_matched"]
    assert all("faithfulness could not be judged" in r["error"] for r in suite["results"])


def test_degenerate_output_is_detected():
    import llm

    assert llm._DEGENERATE.search("| ID | Title |\n|" + "-" * 400 + "|")
    assert not llm._DEGENERATE.search("| ID | Title |\n|----|-------|\n| TC-1 | Hail claim |")
    assert not llm._DEGENERATE.search("=" * 80 + "\nSection\n" + " " * 500)
