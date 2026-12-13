"""Priya's flow: a G-Eval rubric over the insurance golden dataset.

Each case carries an expected_verdict. Three cases are planted regressions
(a $500 -> $5,000 deductible drift, an invented 'acts of God' exclusion, and
collision/comprehensive confusion) that the rubric must FAIL. The test passes
when the judge's verdict matches the expected one - so a green suite means
"the gate catches what it should and lets through what it should".

Run one case:  pytest tests/test_insurance_chatbot.py -k regression-deductible-drift -s
"""

import pytest

from helpers import load_dataset, requires_judge

import metrics  # noqa: E402  (helpers puts backend/ on sys.path)

CASES = load_dataset("golden_dataset.json")


@requires_judge
@pytest.mark.llm
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_coverage_accuracy(case):
    result = metrics.run_insurance_geval(
        input=case["input"],
        actual_output=case["actual_output"],  # swap for a live chatbot call to test a real system
        expected_output=case["expected_output"],
        retrieval_context=case["retrieval_context"],
    )
    verdict = "pass" if result["success"] else "fail"
    print(f"\n[{case['id']}] score={result['score']} verdict={verdict} judge={result['judge']}\n  {result['reason']}")
    assert verdict == case["expected_verdict"], (
        f"expected {case['expected_verdict'].upper()} but the rubric said {verdict.upper()} "
        f"(score {result['score']} vs threshold {result['threshold']}): {result['reason']}"
    )
