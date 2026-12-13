"""Ask AI: retrieve from the knowledge base, then answer with numbered citations.

The response carries the exact context strings the model saw, so the UI can
send {query, context, answer} straight to /api/evaluate/rag and have DeepEval
grade the platform's own answer (relevancy + faithfulness).
"""

from __future__ import annotations

import llm
from kb.store import KnowledgeBase

MIN_RELATIVE_SCORE = 0.15  # drop retrieved chunks far weaker than the best hit

SYSTEM_PROMPT = """You are a QA knowledge assistant. Answer the question using ONLY the numbered sources provided.
Rules:
- Cite sources inline with the source number in square brackets, like [1] or [2][3], right after the claim
  they support. Use exactly that format (no section numbers or other markers inside the brackets).
- If the sources do not contain the answer, say so plainly ("The knowledge base doesn't cover this.") and do not guess.
- Never invent configuration flags, file paths, numbers, test IDs or API names that are not in the sources.
- Be concise. Use short paragraphs or bullet lists; use fenced code blocks for code."""


def relevant(results: list[dict]) -> list[dict]:
    """Keep hits whose fused score is within reach of the best one (always keeps the top hit).

    Weak tail chunks add noise to the prompt and dilute the context DeepEval grades against.
    """
    if not results:
        return results
    floor = results[0]["score"] * MIN_RELATIVE_SCORE
    return [r for i, r in enumerate(results) if i == 0 or r["score"] >= floor]


def ask(kb: KnowledgeBase, question: str, top_k: int = 5, doc_ids: list[str] | None = None) -> dict:
    hits = kb.search(question, top_k=top_k, doc_ids=doc_ids)
    sources = relevant(hits["results"])
    if not sources:
        return {
            "answer": "The knowledge base doesn't have anything relevant to this question yet. "
                      "Ingest some documents first, or rephrase the question.",
            "sources": [], "context": [], "provider": None, "degraded": hits["degraded"],
        }
    blocks = [f"[{i}] ({s['filename']}, chunk {s['chunk_index']})\n{s['text']}" for i, s in enumerate(sources, 1)]
    user = "Sources:\n\n" + "\n\n---\n\n".join(blocks) + f"\n\nQuestion: {question}"
    result = llm.chat(
        [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}],
        temperature=0.1,
    )
    return {
        "answer": result.text,
        "sources": [dict(s, n=i) for i, s in enumerate(sources, 1)],
        "context": [s["text"] for s in sources],
        "provider": result.provider,
        "latency_ms": result.latency_ms,
        "degraded": hits["degraded"],
    }
