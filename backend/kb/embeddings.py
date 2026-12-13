"""Embedding providers for the knowledge base.

An index must use ONE embedding space, so (unlike the judge chain) there is no
per-call fallback between providers: the store records which embedder built
it and re-embeds everything if that changes. When the embedder is unreachable
at query time, search degrades to BM25-only instead of failing.

EMBEDDING_PROVIDER=auto picks NVIDIA, then Gemini, then the offline local
hashing embedder (which needs no key and makes the platform work offline).
"""

from __future__ import annotations

import hashlib
import math
import re

import httpx
import numpy as np

from config import settings

TOKEN_RE = re.compile(r"[A-Za-z0-9_$]+")


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (m / norms).astype(np.float32)


class Embedder:
    id: str = ""
    label: str = ""
    dim: int = 0
    batch_size: int = 32

    def _embed(self, texts: list[str], kind: str) -> list[list[float]]:
        raise NotImplementedError

    def embed(self, texts: list[str], kind: str = "passage") -> np.ndarray:
        """kind is 'passage' for documents and 'query' for search queries."""
        vectors: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            vectors.extend(self._embed(texts[i:i + self.batch_size], kind))
        if not vectors:
            return np.zeros((0, self.dim), dtype=np.float32)
        return _normalize(np.asarray(vectors, dtype=np.float32))


class NvidiaEmbedder(Embedder):
    batch_size = 32

    def __init__(self, api_key: str, model: str, dim: int):
        self.api_key, self.model, self.dim = api_key, model, dim
        self.id = f"nvidia:{model}@{dim}"
        self.label = f"NVIDIA {model.split('/')[-1]} · {dim}d"

    def _embed(self, texts, kind):
        r = httpx.post(
            "https://integrate.api.nvidia.com/v1/embeddings",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "input": texts, "input_type": kind,
                  "encoding_format": "float", "dimensions": self.dim, "truncate": "END"},
            timeout=60,
        )
        r.raise_for_status()
        data = sorted(r.json()["data"], key=lambda d: d["index"])
        return [d["embedding"] for d in data]


class GeminiEmbedder(Embedder):
    batch_size = 50

    def __init__(self, api_key: str, model: str, dim: int):
        self.api_key, self.model, self.dim = api_key, model, dim
        self.id = f"gemini:{model}@{dim}"
        self.label = f"Gemini {model} · {dim}d"

    def _embed(self, texts, kind):
        task = "RETRIEVAL_QUERY" if kind == "query" else "RETRIEVAL_DOCUMENT"
        r = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:batchEmbedContents",
            headers={"x-goog-api-key": self.api_key},
            json={"requests": [{"model": f"models/{self.model}", "content": {"parts": [{"text": t}]},
                                "taskType": task, "outputDimensionality": self.dim} for t in texts]},
            timeout=60,
        )
        r.raise_for_status()
        return [e["values"] for e in r.json()["embeddings"]]


class LocalHashEmbedder(Embedder):
    """Offline signed feature-hashing of unigrams + bigrams (TF, sublinear). No key, no network."""

    batch_size = 1000

    def __init__(self, dim: int):
        self.dim = dim
        self.id = f"local:hash@{dim}"
        self.label = f"Local hashing · {dim}d"

    def _embed(self, texts, kind):
        out = []
        for text in texts:
            vec = np.zeros(self.dim, dtype=np.float32)
            toks = [t.lower() for t in TOKEN_RE.findall(text)]
            feats = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]
            counts: dict[str, int] = {}
            for f in feats:
                counts[f] = counts.get(f, 0) + 1
            for f, c in counts.items():
                h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "little")
                vec[h % self.dim] += (1 if (h >> 63) & 1 else -1) * (1 + math.log(c))
            out.append(vec.tolist())
        return out


def make_embedder() -> Embedder:
    choice = settings.embedding_provider
    dim = settings.embedding_dim
    nvidia_key = settings.api_key_for("nvidia", "nvidia-2")
    gemini_key = settings.api_key_for("gemini")
    if choice in ("auto", "nvidia") and nvidia_key:
        return NvidiaEmbedder(nvidia_key, settings.nvidia_embed_model, dim)
    if choice in ("auto", "gemini") and gemini_key:
        return GeminiEmbedder(gemini_key, settings.gemini_embed_model, dim)
    return LocalHashEmbedder(dim)
