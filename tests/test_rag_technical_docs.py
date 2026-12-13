"""Rahul's flow: semantic, threshold-based RAG checks instead of string matching.

Replaces brittle `assert "code snippet" in response.text` with:
  - AnswerRelevancyMetric  (threshold 0.8): did it answer the question?
  - FaithfulnessMetric     (threshold 0.85): is every claim backed by the docs?

`mtls-config-hallucinated` invents a MESH_TLS_MODE flag and a config path that
appear nowhere in the manual; it must fail faithfulness while staying on-topic.

Run one case:  pytest tests/test_rag_technical_docs.py -k mtls-config-hallucinated -s
"""

import pytest

from helpers import load_dataset, requires_judge

import metrics  # noqa: E402  (helpers puts backend/ on sys.path)

CASES = load_dataset("rag_dataset.json")


def get_rag_response(case: dict) -> str:
    """Fixture data today. To gate a live RAG system, replace with e.g.:

        requests.post("https://your-rag-host/api/ask", json={"q": case["query"]}, timeout=30).json()["answer"]
    """
    return case["actual_output"]


@requires_judge
@pytest.mark.llm
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_rag_answer_quality(case):
    result = metrics.run_rag_check(query=case["query"], context=case["context"], actual_output=get_rag_response(case))
    rel, faith = result["relevancy"], result["faithfulness"]
    verdict = "pass" if result["success"] else "fail"
    print(f"\n[{case['id']}] relevancy={rel.get('score')} ({rel.get('judge')}) "
          f"faithfulness={faith.get('score')} ({faith.get('judge')}) -> {verdict}\n  {faith.get('reason')}")
    assert rel.get("error") is None and faith.get("error") is None, "judge chain exhausted"
    assert verdict == case["expected_verdict"], f"relevancy: {rel['reason']} | faithfulness: {faith['reason']}"


@requires_judge
@pytest.mark.llm
def test_hallucinated_flag_is_on_topic_but_unfaithful():
    case = next(c for c in CASES if c["id"] == "mtls-config-hallucinated")
    result = metrics.run_rag_check(query=case["query"], context=case["context"], actual_output=case["actual_output"])
    # An unjudged metric also has success=False; without this the test would pass during an outage.
    assert result.get("error") is None, result.get("error")
    assert result["relevancy"]["success"], "the hallucinated answer should still read as on-topic"
    assert not result["faithfulness"]["success"], "the invented MESH_TLS_MODE flag must fail faithfulness"
