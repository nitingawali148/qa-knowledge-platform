"""Integration tests against a RUNNING backend (real judge LLM calls).

Skipped unless API_BASE_URL is set. CI (.github/workflows/backend-integration.yml)
starts uvicorn with a small per-client limit (RATE_LIMIT_PER_CLIENT_PER_HOUR=5) and
an INTERNAL_API_SECRET, then runs:

    API_BASE_URL=http://127.0.0.1:8000 INTERNAL_API_SECRET=... pytest backend/tests/test_api_integration.py

Each test uses its own X-Client-IP so per-client quotas don't interfere; the
rate-limit test reuses the insurance-suite client on purpose.
"""

from __future__ import annotations

import os
import uuid

import pytest
import requests

BASE = os.getenv("API_BASE_URL", "").rstrip("/")
SECRET = os.getenv("INTERNAL_API_SECRET", "")
TIMEOUT = 600

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not BASE, reason="API_BASE_URL not set (no running backend)"),
]


def headers(client: str | None = None, key: str | None = SECRET) -> dict:
    h = {"X-Client-IP": client or f"it-{uuid.uuid4().hex[:8]}"}
    if key is not None:
        h["X-Internal-Api-Key"] = key
    return h


@pytest.fixture(scope="module")
def insurance_suite():
    """Run the insurance regression suite once, as client 'it-suite'."""
    r = requests.post(f"{BASE}/api/evaluate/insurance/batch", headers=headers("it-suite"), timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def test_health():
    r = requests.get(f"{BASE}/health", timeout=30)
    assert r.status_code == 200
    assert r.json()["providers"] >= 1


@pytest.mark.skipif(not SECRET, reason="auth disabled (INTERNAL_API_SECRET not set)")
def test_post_without_key_is_rejected():
    r = requests.post(f"{BASE}/api/evaluate/rag/batch", headers=headers(key=None), timeout=30)
    assert r.status_code == 401


@pytest.mark.skipif(not SECRET, reason="auth disabled (INTERNAL_API_SECRET not set)")
def test_post_with_wrong_key_is_rejected():
    r = requests.post(f"{BASE}/api/evaluate/rag/batch", headers=headers(key="wrong"), timeout=30)
    assert r.status_code == 401


def test_datasets_are_exposed():
    golden = requests.get(f"{BASE}/api/golden-dataset", timeout=30).json()
    rag = requests.get(f"{BASE}/api/rag-dataset", timeout=30).json()
    assert {c["id"] for c in golden} >= {"comprehensive-storm-tree-branch", "regression-deductible-drift"}
    assert any(c["id"] == "mtls-config-hallucinated" for c in rag)


def test_field_length_cap():
    body = {"query": "q", "context": ["c"], "actual_output": "x" * 7000}
    r = requests.post(f"{BASE}/api/evaluate/rag", json=body, headers=headers(), timeout=30)
    assert r.status_code == 422


def test_single_insurance_eval_shape():
    body = {
        "input": "Is hail damage covered?",
        "actual_output": "Yes, hail is covered under Comprehensive with a $500 deductible.",
        "expected_output": "Hail is covered under Comprehensive; $500 deductible.",
        "retrieval_context": ["Comprehensive covers hail. The comprehensive deductible is $500."],
    }
    r = requests.post(f"{BASE}/api/evaluate/insurance", json=body, headers=headers(), timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    data = r.json()
    assert set(data) >= {"score", "threshold", "success", "reason", "judge"}
    assert 0.0 <= data["score"] <= 1.0


def test_insurance_regression_suite(insurance_suite):
    mismatches = [(c["id"], c.get("score"), c.get("reason") or c.get("error"))
                  for c in insurance_suite["results"] if not c["matches_expected"]]
    assert not mismatches, f"G-Eval verdicts that differ from the golden dataset: {mismatches}"


def test_batch_rate_limit_is_atomic(insurance_suite):
    # 'it-suite' spent 4 of its 5 units on the insurance suite; the RAG suite needs 3.
    r = requests.post(f"{BASE}/api/evaluate/rag/batch", headers=headers("it-suite"), timeout=60)
    assert r.status_code == 429
    assert "needs 3" in r.json()["detail"]


def test_rag_regression_suite():
    r = requests.post(f"{BASE}/api/evaluate/rag/batch", headers=headers(), timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    results = {c["id"]: c for c in r.json()["results"]}
    hallucinated = results["mtls-config-hallucinated"]
    assert hallucinated["faithfulness"]["success"] is False, "invented flag/path was not caught"
    mismatches = [i for i, c in results.items() if not c["matches_expected"]]
    assert not mismatches, f"RAG verdicts that differ from the dataset: {mismatches}"


def test_kb_ingest_search_and_delete():
    marker = f"ZEBRA-{uuid.uuid4().hex[:6]}"
    content = f"Release checklist: run the {marker} smoke suite before every production deploy.".encode()
    up = requests.post(f"{BASE}/api/kb/ingest", headers=headers(),
                       files=[("files", (f"{marker}.md", content, "text/markdown"))], timeout=120)
    assert up.status_code == 200, up.text
    result = up.json()["results"][0]
    assert result["ok"], result
    doc_id = result["document"]["id"]
    try:
        hits = requests.post(f"{BASE}/api/kb/search", headers=headers(), timeout=60,
                             json={"query": f"{marker} smoke suite", "top_k": 3}).json()
        assert hits["results"] and hits["results"][0]["doc_id"] == doc_id
    finally:
        requests.delete(f"{BASE}/api/kb/documents/{doc_id}", headers=headers(), timeout=30)
