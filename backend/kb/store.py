"""Local knowledge-base store: documents, chunks, dense vectors and a BM25 index.

Persisted under STORAGE_DIR/kb as meta.json (documents + chunks) and
vectors.npy (one L2-normalised row per chunk, same order as chunks). Hybrid
search fuses min-max-normalised dense cosine and BM25 scores:

    hybrid = alpha * dense_norm + (1 - alpha) * bm25_norm      (alpha = HYBRID_ALPHA)

If the embedder fails at query time, search silently degrades to BM25-only
and reports degraded=True.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

import numpy as np

from config import settings
from kb.chunker import approx_tokens, chunk_text
from kb.embeddings import Embedder, make_embedder
from kb.parsers import extension_of, extract_text

log = logging.getLogger("qa.kb")

TOKEN_RE = re.compile(r"[A-Za-z0-9_$]+")
STOPWORDS = set(
    "a an and are as at be by for from has have how i in is it its of on or that the this to was were what when "
    "where which who will with do does can my me you your we our".split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in (w.lower() for w in TOKEN_RE.findall(text)) if t not in STOPWORDS]


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.n = len(docs)
        self.lengths = np.array([len(d) for d in docs], dtype=np.float32)
        self.avgdl = float(self.lengths.mean()) if self.n else 0.0
        self.postings: dict[str, list[tuple[int, int]]] = {}
        for i, d in enumerate(docs):
            for term, tf in Counter(d).items():
                self.postings.setdefault(term, []).append((i, tf))

    def scores(self, query: list[str]) -> np.ndarray:
        out = np.zeros(self.n, dtype=np.float32)
        if not self.n:
            return out
        for term in set(query):
            plist = self.postings.get(term)
            if not plist:
                continue
            idf = math.log(1 + (self.n - len(plist) + 0.5) / (len(plist) + 0.5))
            for i, tf in plist:
                denom = tf + self.k1 * (1 - self.b + self.b * self.lengths[i] / (self.avgdl or 1))
                out[i] += idf * tf * (self.k1 + 1) / denom
        return out


def _minmax(x: np.ndarray) -> np.ndarray:
    if x.size == 0:
        return x
    lo, hi = float(x.min()), float(x.max())
    if hi - lo < 1e-9:
        return np.where(x > 0, 1.0, 0.0).astype(np.float32)
    return ((x - lo) / (hi - lo)).astype(np.float32)


class KnowledgeBase:
    def __init__(self, root: Path, embedder: Embedder | None = None):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.embedder = embedder or make_embedder()
        self._lock = threading.RLock()
        self.documents: dict[str, dict] = {}
        self.chunks: list[dict] = []
        self.vectors = np.zeros((0, self.embedder.dim), dtype=np.float32)
        self.embedder_id = self.embedder.id
        self.dense_ready = True
        self._bm25 = BM25([])
        self._load()

    # ---------- persistence ----------
    @property
    def _meta_path(self) -> Path:
        return self.root / "meta.json"

    @property
    def _vec_path(self) -> Path:
        return self.root / "vectors.npy"

    def _load(self) -> None:
        if not self._meta_path.exists():
            return
        meta = json.loads(self._meta_path.read_text(encoding="utf-8"))
        self.documents = {d["id"]: d for d in meta.get("documents", [])}
        self.chunks = meta.get("chunks", [])
        stored_embedder = meta.get("embedder_id")
        if self._vec_path.exists():
            self.vectors = np.load(self._vec_path)
        self._rebuild_bm25()
        if stored_embedder != self.embedder.id or len(self.vectors) != len(self.chunks):
            log.warning("Index was built with %s, current embedder is %s: re-embedding in background",
                        stored_embedder, self.embedder.id)
            self.dense_ready = False
            threading.Thread(target=self._reembed_all, daemon=True).start()

    def _save(self) -> None:
        meta = {"embedder_id": self.embedder_id, "documents": list(self.documents.values()), "chunks": self.chunks}
        tmp = self._meta_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._meta_path)
        with open(self._vec_path, "wb") as f:
            np.save(f, self.vectors)

    def _reembed_all(self) -> None:
        try:
            texts = [c["text"] for c in self.chunks]
            vectors = self.embedder.embed(texts, "passage") if texts else np.zeros((0, self.embedder.dim), np.float32)
            with self._lock:
                self.vectors = vectors
                self.embedder_id = self.embedder.id
                self.dense_ready = True
                self._save()
            log.info("Re-embedded %d chunks with %s", len(texts), self.embedder.id)
        except Exception:  # noqa: BLE001
            log.exception("Re-embedding failed; search stays BM25-only until the next restart")

    def _rebuild_bm25(self) -> None:
        self._bm25 = BM25([tokenize(c["text"]) for c in self.chunks])

    # ---------- documents ----------
    def ingest(self, filename: str, data: bytes) -> dict:
        """Parse, chunk, embed and store one file. Re-uploading identical bytes replaces the old copy."""
        started = time.perf_counter()
        text = extract_text(filename, data)
        if not text.strip():
            raise ValueError(f"No extractable text in '{filename}' (scanned PDF or empty file?)")
        pieces = chunk_text(text, settings.chunk_size_tokens, settings.chunk_overlap_tokens)
        vectors = self.embedder.embed(pieces, "passage")  # before taking the lock: slow network call

        sha = hashlib.sha256(data).hexdigest()
        doc_id = uuid.uuid4().hex[:12]
        doc = {
            "id": doc_id,
            "filename": filename,
            "ext": extension_of(filename).lstrip("."),
            "size_bytes": len(data),
            "sha256": sha,
            "n_chunks": len(pieces),
            "n_tokens": approx_tokens(text),
            "created_at": time.time(),
        }
        new_chunks = [
            {"id": f"{doc_id}-{i}", "doc_id": doc_id, "index": i, "text": t, "tokens": approx_tokens(t)}
            for i, t in enumerate(pieces)
        ]
        with self._lock:
            replaced = [d["id"] for d in self.documents.values() if d["sha256"] == sha]
            for old in replaced:
                self._delete_locked(old)
            self.documents[doc_id] = doc
            self.chunks.extend(new_chunks)
            self.vectors = np.vstack([self.vectors, vectors]) if len(self.vectors) else vectors
            self._rebuild_bm25()
            self._save()
        doc = dict(doc, replaced=replaced, duration_ms=int((time.perf_counter() - started) * 1000))
        return doc

    def _delete_locked(self, doc_id: str) -> bool:
        if doc_id not in self.documents:
            return False
        keep = [i for i, c in enumerate(self.chunks) if c["doc_id"] != doc_id]
        self.chunks = [self.chunks[i] for i in keep]
        self.vectors = self.vectors[keep] if len(self.vectors) else self.vectors
        del self.documents[doc_id]
        return True

    def delete(self, doc_id: str) -> bool:
        with self._lock:
            ok = self._delete_locked(doc_id)
            if ok:
                self._rebuild_bm25()
                self._save()
            return ok

    def list_documents(self) -> list[dict]:
        with self._lock:
            return sorted(self.documents.values(), key=lambda d: d["created_at"], reverse=True)

    def get_chunks(self, doc_id: str) -> list[dict]:
        with self._lock:
            return [c for c in self.chunks if c["doc_id"] == doc_id]

    def stats(self) -> dict:
        with self._lock:
            return {
                "documents": len(self.documents),
                "chunks": len(self.chunks),
                "tokens": sum(d.get("n_tokens", 0) for d in self.documents.values()),
                "embedder": self.embedder.label,
                "embedder_id": self.embedder.id,
                "dense_ready": self.dense_ready,
                "by_type": dict(Counter(d["ext"] for d in self.documents.values())),
            }

    # ---------- search ----------
    def search(self, query: str, top_k: int = 5, doc_ids: list[str] | None = None,
               file_types: list[str] | None = None, mode: str = "hybrid") -> dict:
        started = time.perf_counter()
        with self._lock:
            chunks, vectors, bm25 = self.chunks, self.vectors, self._bm25
            dense_ready = self.dense_ready
        if not chunks:
            return {"results": [], "degraded": False, "mode": mode, "took_ms": 0}

        bm25_scores = bm25.scores(tokenize(query))
        dense_scores = np.zeros(len(chunks), dtype=np.float32)
        degraded = False
        if mode != "bm25":
            if dense_ready and len(vectors) == len(chunks):
                try:
                    q = self.embedder.embed([query], "query")[0]
                    dense_scores = vectors @ q
                except Exception as e:  # noqa: BLE001
                    log.warning("query embedding failed, falling back to BM25-only: %s", e)
                    degraded = True
            else:
                degraded = True

        mask = np.ones(len(chunks), dtype=bool)
        if doc_ids:
            allowed = set(doc_ids)
            mask &= np.array([c["doc_id"] in allowed for c in chunks])
        if file_types:
            types = {t.lower().lstrip(".") for t in file_types}
            with self._lock:
                ext_of = {d["id"]: d["ext"] for d in self.documents.values()}
            mask &= np.array([ext_of.get(c["doc_id"]) in types for c in chunks])

        alpha = 0.0 if (degraded or mode == "bm25") else (1.0 if mode == "dense" else settings.hybrid_alpha)
        idx = np.flatnonzero(mask)
        if idx.size == 0:
            return {"results": [], "degraded": degraded, "mode": mode, "took_ms": 0}
        hybrid = alpha * _minmax(dense_scores[idx]) + (1 - alpha) * _minmax(bm25_scores[idx])
        order = idx[np.argsort(-hybrid)][:top_k]
        hybrid_by_idx = dict(zip(idx.tolist(), hybrid.tolist()))

        with self._lock:
            docs = dict(self.documents)
        results = []
        for i in order.tolist():
            c = chunks[i]
            if hybrid_by_idx[i] <= 0 and bm25_scores[i] <= 0 and dense_scores[i] <= 0:
                continue
            d = docs.get(c["doc_id"], {})
            results.append({
                "chunk_id": c["id"],
                "doc_id": c["doc_id"],
                "filename": d.get("filename", "?"),
                "ext": d.get("ext", ""),
                "chunk_index": c["index"],
                "text": c["text"],
                "score": round(float(hybrid_by_idx[i]), 4),
                "dense": round(float(dense_scores[i]), 4),
                "bm25": round(float(bm25_scores[i]), 4),
            })
        return {"results": results, "degraded": degraded, "mode": mode,
                "took_ms": int((time.perf_counter() - started) * 1000)}
