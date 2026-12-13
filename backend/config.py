"""Central settings, read once from the environment (and a .env file if present).

Every tunable lives here so main.py, metrics.py, the knowledge base and the
rate limiter never read os.environ directly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent

# backend/.env wins over the repo-root .env; real environment variables win over both.
load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(ROOT_DIR / ".env", override=False)

# DeepEval phones home unless told not to; this project never wants that.
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
os.environ.setdefault("ERROR_REPORTING", "NO")


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class ProviderSpec:
    """One link in the judge/generation fallback chain (all OpenAI-compatible)."""

    key: str  # stable id, e.g. "groq"
    label: str  # human label shown in the UI
    base_url: str
    api_key: str
    model: str
    json_mode: bool  # send response_format={"type": "json_object"}

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.model)

    @property
    def display(self) -> str:
        return f"{self.key}/{self.model}"


def _provider_chain() -> list[ProviderSpec]:
    groq_key = _env("GROQ_API_KEY") or _env("LOCAL_MODEL_API_KEY")
    gemini_base = "https://generativelanguage.googleapis.com/v1beta/openai/"
    nvidia_base = "https://integrate.api.nvidia.com/v1"
    nvidia_model = _env("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
    chain = [
        ProviderSpec("groq", "Groq", "https://api.groq.com/openai/v1", groq_key,
                     _env("GROQ_MODEL", "openai/gpt-oss-120b"), True),
        # Groq meters tokens per model, so a second model name is a separate daily bucket.
        ProviderSpec("groq-2", "Groq (2nd model)", "https://api.groq.com/openai/v1", groq_key,
                     _env("GROQ_MODEL_2", "openai/gpt-oss-20b"), True),
        ProviderSpec("gemini", "Gemini", gemini_base, _env("GEMINI_API_KEY"),
                     _env("GEMINI_MODEL_NAME", "gemini-3.8-flash"), True),
        ProviderSpec("gemini-2", "Gemini (2nd model)", gemini_base, _env("GEMINI_API_KEY"),
                     _env("GEMINI_MODEL_NAME_2", "gemini-3.5-flash-lite"), True),
        ProviderSpec("nvidia", "NVIDIA NIM", nvidia_base, _env("NVIDIA_API_KEY"), nvidia_model, False),
        ProviderSpec("nvidia-2", "NVIDIA NIM (2nd key)", nvidia_base, _env("NVIDIA_API_KEY_2"), nvidia_model, False),
        ProviderSpec("cohere", "Cohere", "https://api.cohere.ai/compatibility/v1", _env("COHERE_API_KEY"),
                     _env("COHERE_MODEL", "command-a-03-2025"), False),
        ProviderSpec("mistral", "Mistral", "https://api.mistral.ai/v1", _env("MISTRAL_API_KEY"),
                     _env("MISTRAL_MODEL", "mistral-small-latest"), True),
    ]
    return chain


@dataclass(frozen=True)
class Settings:
    providers: list[ProviderSpec] = field(default_factory=_provider_chain)

    # Security / abuse limits
    internal_api_secret: str = field(default_factory=lambda: _env("INTERNAL_API_SECRET"))
    rate_limit_per_client_per_hour: int = field(default_factory=lambda: _int("RATE_LIMIT_PER_CLIENT_PER_HOUR", 40))
    rate_limit_global_daily: int = field(default_factory=lambda: _int("RATE_LIMIT_GLOBAL_DAILY", 600))

    # LLM call behaviour
    llm_timeout_s: float = field(default_factory=lambda: _float("LLM_TIMEOUT_SECONDS", 90))
    batch_concurrency: int = field(default_factory=lambda: max(1, _int("BATCH_CONCURRENCY", 2)))

    # Metric thresholds (defaults; requests may override within [0, 1])
    insurance_threshold: float = field(default_factory=lambda: _float("INSURANCE_THRESHOLD", 0.7))
    relevancy_threshold: float = field(default_factory=lambda: _float("RELEVANCY_THRESHOLD", 0.8))
    faithfulness_threshold: float = field(default_factory=lambda: _float("FAITHFULNESS_THRESHOLD", 0.85))
    faithfulness_penalize_ambiguous: bool = field(
        default_factory=lambda: _env("FAITHFULNESS_PENALIZE_AMBIGUOUS", "true").lower() in ("1", "true", "yes"))

    # Knowledge base
    embedding_provider: str = field(default_factory=lambda: _env("EMBEDDING_PROVIDER", "auto").lower())
    nvidia_embed_model: str = field(default_factory=lambda: _env("NVIDIA_EMBED_MODEL", "nvidia/nemotron-3.5-embed-1b"))
    gemini_embed_model: str = field(default_factory=lambda: _env("GEMINI_EMBED_MODEL", "gemini-embedding-001"))
    embedding_dim: int = field(default_factory=lambda: _int("EMBEDDING_DIM", 1024))
    chunk_size_tokens: int = field(default_factory=lambda: _int("CHUNK_SIZE_TOKENS", 500))
    chunk_overlap_tokens: int = field(default_factory=lambda: _int("CHUNK_OVERLAP_TOKENS", 100))
    hybrid_alpha: float = field(default_factory=lambda: _float("HYBRID_ALPHA", 0.6))
    max_upload_mb: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 10))
    max_files_per_upload: int = field(default_factory=lambda: _int("MAX_FILES_PER_UPLOAD", 20))

    storage_dir: Path = field(default_factory=lambda: Path(_env("STORAGE_DIR", str(BACKEND_DIR / "storage"))))
    data_dir: Path = BACKEND_DIR / "data"

    @property
    def active_providers(self) -> list[ProviderSpec]:
        return [p for p in self.providers if p.configured]

    def provider(self, key: str) -> ProviderSpec | None:
        return next((p for p in self.providers if p.key == key), None)

    def api_key_for(self, *keys: str) -> str:
        """First non-empty API key among the named providers."""
        for key in keys:
            spec = self.provider(key)
            if spec and spec.api_key:
                return spec.api_key
        return ""


settings = Settings()
