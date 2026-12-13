"""Shared helpers for the DeepEval suites (kept out of conftest.py so imports are unambiguous)."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from config import settings  # noqa: E402  (also loads .env)


def load_dataset(name: str) -> list[dict]:
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


requires_judge = pytest.mark.skipif(
    not settings.active_providers,
    reason="No judge LLM configured: set GROQ_API_KEY (or another provider key) in .env",
)
