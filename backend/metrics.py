"""DeepEval metrics, each judged through the provider fallback chain.

- run_insurance_geval: G-Eval rubric (manual-QA flow, threshold 0.7 by default)
- run_rag_check: AnswerRelevancy + Faithfulness (automation/CI flow, 0.8 / 0.85)

Every metric falls back independently: on one RAG check, relevancy may be
answered by Groq while faithfulness had to walk further down the chain. The
`judge` field on each result reports which link answered.

DeepEval is imported lazily (it takes tens of seconds to import on a cold
machine) so the API can start serving knowledge-base routes immediately;
main.py warms it up in a background thread at startup.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from typing import Any, Callable

import llm
from config import ProviderSpec, settings

log = logging.getLogger("qa.metrics")

DEFAULT_INSURANCE_STEPS = [
    "List every factual claim in the actual output about coverage, deductibles, limits, exclusions and conditions.",
    "Check each claim against the retrieval context (the policy text). A number, coverage type, exclusion or "
    "condition that differs from, or is absent from, the retrieval context is a critical error.",
    "Compare the actual output with the expected output on the same facts. Different wording is fine; "
    "different facts are not.",
    "Give a low score if there is any critical error, even if the rest of the answer is correct. Give a high "
    "score only when every claim is supported by the retrieval context and agrees with the expected output.",
]

_de: SimpleNamespace | None = None
_de_lock = threading.Lock()


def _parse_json(text: str) -> Any:
    """Extract the first JSON object from a model reply (tolerates code fences and trailing commas)."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"judge returned no JSON object: {text[:200]!r}")
    raw = text[start:end + 1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return json.loads(re.sub(r",\s*([\]}])", r"\1", raw))


def deepeval_ns() -> SimpleNamespace:
    """Import DeepEval once and build the chain-aware judge class."""
    global _de
    with _de_lock:
        if _de is not None:
            return _de
        started = time.perf_counter()
        from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, GEval
        from deepeval.models import DeepEvalBaseLLM
        from deepeval.test_case import LLMTestCase, SingleTurnParams

        class ChainJudge(DeepEvalBaseLLM):
            """A DeepEval judge backed by one OpenAI-compatible provider spec."""

            def __init__(self, spec: ProviderSpec):
                self.spec = spec
                super().__init__(spec.model)

            def load_model(self, *args, **kwargs):
                return self

            def generate(self, prompt: str, schema=None, **kwargs):
                text = llm.complete(
                    self.spec,
                    [{"role": "user", "content": prompt}],
                    json_mode=schema is not None,
                    temperature=0.0,
                )
                if schema is None:
                    return text
                return schema.model_validate(_parse_json(text))

            async def a_generate(self, prompt: str, schema=None, **kwargs):
                return await asyncio.to_thread(self.generate, prompt, schema)

            def get_model_name(self, *args, **kwargs) -> str:
                return self.spec.display

        _de = SimpleNamespace(
            GEval=GEval,
            AnswerRelevancyMetric=AnswerRelevancyMetric,
            FaithfulnessMetric=FaithfulnessMetric,
            LLMTestCase=LLMTestCase,
            Params=SingleTurnParams,
            ChainJudge=ChainJudge,
        )
        log.info("DeepEval loaded in %.1fs", time.perf_counter() - started)
        return _de


def warm_up() -> None:
    try:
        deepeval_ns()
    except Exception:  # noqa: BLE001
        log.exception("DeepEval warm-up failed")


def _measure_with_fallback(build_metric: Callable[[Any], Any], test_case: Any) -> dict:
    """Run one metric, walking the chain until a provider produces a score."""
    de = deepeval_ns()
    links = llm.chain()
    if not links:
        raise llm.NoProvidersConfigured(
            "No judge LLM configured. Set GROQ_API_KEY (or another provider key) in .env."
        )
    errors: list[str] = []
    for spec in links:
        metric = build_metric(de.ChainJudge(spec))
        started = time.perf_counter()
        try:
            metric.measure(test_case, _show_indicator=False)
            if metric.score is None or getattr(metric, "error", None):
                raise RuntimeError(getattr(metric, "error", None) or "metric produced no score")
            score = float(metric.score)
            return {
                "score": round(score, 4),
                "threshold": metric.threshold,
                "success": score >= metric.threshold,
                "reason": metric.reason or "",
                "judge": llm.provider_label(spec),
                "latency_ms": int((time.perf_counter() - started) * 1000),
            }
        except Exception as e:  # noqa: BLE001 - any judge error moves to the next link
            msg = f"{spec.display}: {type(e).__name__}: {str(e)[:300]}"
            log.warning("judge fallback - %s", msg)
            errors.append(msg)
    raise llm.AllProvidersFailed(errors)


def run_insurance_geval(*, input: str, actual_output: str, expected_output: str | None = None,
                        retrieval_context: list[str] | None = None, criteria: str | None = None,
                        evaluation_steps: list[str] | None = None, threshold: float | None = None) -> dict:
    de = deepeval_ns()
    P = de.Params
    params = [P.INPUT, P.ACTUAL_OUTPUT]
    if expected_output:
        params.append(P.EXPECTED_OUTPUT)
    if retrieval_context:
        params.append(P.RETRIEVAL_CONTEXT)
    steps = [s.strip() for s in (evaluation_steps or []) if s.strip()]
    if not steps and not (criteria and criteria.strip()):
        steps = DEFAULT_INSURANCE_STEPS
    thr = settings.insurance_threshold if threshold is None else threshold

    def build(judge):
        return de.GEval(
            name="Coverage Accuracy",
            evaluation_params=params,
            criteria=None if steps else criteria,
            evaluation_steps=steps or None,
            model=judge,
            threshold=thr,
            async_mode=False,
        )

    case = de.LLMTestCase(
        input=input,
        actual_output=actual_output,
        expected_output=expected_output or None,
        retrieval_context=retrieval_context or None,
    )
    return _measure_with_fallback(build, case)


def run_rag_check(*, query: str, context: list[str], actual_output: str,
                  relevancy_threshold: float | None = None,
                  faithfulness_threshold: float | None = None) -> dict:
    de = deepeval_ns()
    rel_thr = settings.relevancy_threshold if relevancy_threshold is None else relevancy_threshold
    faith_thr = settings.faithfulness_threshold if faithfulness_threshold is None else faithfulness_threshold
    case = de.LLMTestCase(input=query, actual_output=actual_output, retrieval_context=context)

    def rel(judge):
        return de.AnswerRelevancyMetric(threshold=rel_thr, model=judge, eval_mode="llm", async_mode=False)

    def faith(judge):
        # penalize_ambiguous_claims: a claim the context never mentions (an invented flag or
        # file path) counts against faithfulness, not just claims that contradict it.
        return de.FaithfulnessMetric(threshold=faith_thr, model=judge, eval_mode="llm", async_mode=False,
                                     penalize_ambiguous_claims=settings.faithfulness_penalize_ambiguous)

    # The two metrics are independent, so run them side by side.
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_rel = pool.submit(_measure_with_fallback, rel, case)
        f_faith = pool.submit(_measure_with_fallback, faith, case)
        relevancy, faithfulness = _result_or_error(f_rel), _result_or_error(f_faith)

    ok = bool(relevancy.get("success")) and bool(faithfulness.get("success"))
    result = {"success": ok, "relevancy": relevancy, "faithfulness": faithfulness}
    unjudged = [name for name, m in (("relevancy", relevancy), ("faithfulness", faithfulness)) if m.get("error")]
    if unjudged:
        # No verdict at all. Callers must not read success=False as a FAIL: for a case
        # expected to fail, that would turn an outage into a green gate.
        result["error"] = (f"{' and '.join(unjudged)} could not be judged: "
                           "every judge provider failed or is rate-limited")
    return result


def _result_or_error(future) -> dict:
    try:
        return future.result()
    except llm.AllProvidersFailed as e:
        return {"score": None, "success": False, "reason": "", "judge": None, "error": str(e)}


def run_suite(cases: list[dict], evaluate_case: Callable[[dict], dict]) -> list[dict]:
    """Evaluate dataset cases with bounded concurrency, preserving order."""
    def safe(case: dict) -> dict:
        try:
            return evaluate_case(case)
        except Exception as e:  # noqa: BLE001 - one failing case must not sink the batch
            log.exception("suite case %s failed", case.get("id"))
            return {"id": case.get("id"), "success": False, "error": f"{type(e).__name__}: {e}"}

    with ThreadPoolExecutor(max_workers=settings.batch_concurrency) as pool:
        return list(pool.map(safe, cases))
