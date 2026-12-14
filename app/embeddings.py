"""Pluggable dense embedding providers for hybrid (vector + BM25) retrieval.

Providers (selected by EMBEDDING_PROVIDER = auto | qwen3 | openai | sentence-transformers | hashing):

1. "openai"                - any OpenAI-compatible /v1/embeddings API (OPENAI_API_KEY,
                             optional EMBEDDING_BASE_URL, EMBEDDING_MODEL).
2. "sentence-transformers" - local multilingual model (default
                             paraphrase-multilingual-MiniLM-L12-v2, override with EMBEDDING_MODEL).
                             Needs: pip install -r requirements-ml.txt
3. "hashing"               - deterministic, dependency-free dense vectors built from normalized
                             word unigrams/bigrams + character n-grams with the signed hashing
                             trick (L2-normalized). Works 100% offline, so vector retrieval is
                             exercised in tests / CI with zero downloads.
4. "qwen3"                 - local Qwen3-Embedding-0.6B FP16 through Ollama's /api/embed.

"auto" (default): OpenAI if OPENAI_API_KEY is set, otherwise sentence-transformers if it is
installed AND its model is already in the local Hugging Face cache, otherwise hashing.
An explicitly selected Qwen3 provider fails indexing if Ollama is unavailable. This preserves existing
vectors and avoids silently switching models. The older provider choices retain their hashing fallback.
Embeddings never see personal data: only knowledge-base text and PII-masked queries are embedded.
"""
from __future__ import annotations

import hashlib
import logging
import math
import os
import re
from pathlib import Path
from typing import Callable, Sequence

from .language import detect_lang

log = logging.getLogger(__name__)

Vector = list[float]
Tokenizer = Callable[[str], list[str]]

try:  # NumPy is optional; it only speeds up batch cosine similarity.
    import numpy as _np
except ImportError:  # pragma: no cover - exercised only without numpy
    _np = None

DEFAULT_ST_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_OPENAI_MODEL = "text-embedding-3-small"
QWEN3_MODEL = "qwen3-embedding:0.6b-fp16"
QWEN3_QUERY_INSTRUCTION = "Given a question about Egyptian tax, retrieve relevant passages that answer the question"
QWEN3_ENGLISH_QUERY_INSTRUCTION = (
    "Given an English question about Egyptian taxation, retrieve the official passage relevant to the question, "
    "regardless of the language of the passage"
)

_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_WORD = re.compile(r"\w+", re.UNICODE)


def _basic_norm(text: str) -> str:
    text = _DIACRITICS.sub("", (text or "").lower())
    text = re.sub("[إأآٱ]", "ا", text)
    return text.replace("ى", "ي").replace("ة", "ه")


def l2_normalize(v: Sequence[float]) -> Vector:
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n > 0 else [0.0 for _ in v]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity (vectors are usually pre-normalized, but do not assume it)."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / den if den else 0.0


def cosine_many(q: Sequence[float], matrix: Sequence[Sequence[float]]) -> list[float]:
    if not matrix:
        return []
    if _np is not None:
        m = _np.asarray(matrix, dtype=float)
        qv = _np.asarray(q, dtype=float)
        norms = _np.linalg.norm(m, axis=1) * (float(_np.linalg.norm(qv)) or 1.0)
        norms[norms == 0] = 1.0
        return (m @ qv / norms).tolist()
    return [cosine(q, row) for row in matrix]


class EmbeddingProvider:
    name = "base"
    dim = 0
    hybrid_semantic_weight: float | None = None  # None keeps the original raw-BM25 blend.
    #: cosine above which a dense match alone is trusted enough to answer (provider-specific scale)
    dense_threshold = 0.6
    #: semantic veto: a lexical match whose best passage cosine is below this is treated as a false
    #: positive (0 disables the veto; hashing vectors are lexical themselves so they do not veto)
    dense_floor = 0.0

    def embed(self, texts: Sequence[str]) -> list[Vector]:  # pragma: no cover - interface
        raise NotImplementedError

    def embed_one(self, text: str) -> Vector:
        return self.embed([text])[0]

    def info(self) -> dict:
        return {"provider": self.name, "dim": self.dim, "dense_threshold": self.dense_threshold,
                "dense_floor": self.dense_floor}


class HashingEmbedder(EmbeddingProvider):
    """Deterministic dense vectors via the signed hashing trick (offline, no model download).

    Features: normalized/stemmed word unigrams (w=1.0), word bigrams (w=0.6) and character
    3-/4-grams inside each word (w=0.35). The char n-grams give fuzzy matching for Arabic
    morphology (prefixes/suffixes) and typos.
    """

    name = "hashing"
    # calibrated on the starter + official corpus: off-topic queries peak ~0.21, misspelled on-topic ~0.33-0.5
    dense_threshold = 0.35

    def __init__(self, dim: int = 512, tokenizer: Tokenizer | None = None) -> None:
        self.dim = dim
        self.tokenizer = tokenizer

    def _features(self, text: str) -> list[tuple[str, float]]:
        if self.tokenizer:
            toks = self.tokenizer(text)
        else:
            toks = [w for w in _WORD.findall(_basic_norm(text)) if len(w) > 1]
        feats: list[tuple[str, float]] = [("w:" + t, 1.0) for t in toks]
        feats += [("b:%s_%s" % (a, b), 0.6) for a, b in zip(toks, toks[1:])]
        for t in toks:
            padded = "<%s>" % t
            for n in (3, 4):
                if len(padded) >= n:
                    feats += [("c%d:%s" % (n, padded[i:i + n]), 0.35) for i in range(len(padded) - n + 1)]
        return feats

    def _vector(self, text: str) -> Vector:
        vec = [0.0] * self.dim
        for feat, w in self._features(text):
            h = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(h[:4], "little") % self.dim
            sign = 1.0 if h[4] & 1 else -1.0
            vec[idx] += sign * w
        return l2_normalize(vec)

    def embed(self, texts: Sequence[str]) -> list[Vector]:
        return [self._vector(t) for t in texts]


class SentenceTransformerEmbedder(EmbeddingProvider):
    name = "sentence-transformers"
    dense_threshold = 0.62  # calibrated: off-topic peaks ~0.52, on-topic AR/EN queries 0.64-0.85
    dense_floor = 0.33

    def __init__(self, model_name: str | None = None) -> None:
        from sentence_transformers import SentenceTransformer  # heavy, optional

        self.model_name = model_name or os.environ.get("EMBEDDING_MODEL") or DEFAULT_ST_MODEL
        self._model = SentenceTransformer(self.model_name, device=os.environ.get("EMBEDDING_DEVICE", "cpu"))
        get_dim = getattr(self._model, "get_embedding_dimension", None) or self._model.get_sentence_embedding_dimension
        self.dim = int(get_dim() or 0)
        self.name = "sentence-transformers:" + self.model_name.split("/")[-1]

    def embed(self, texts: Sequence[str]) -> list[Vector]:
        prefix = "query: " if "e5" in self.model_name.lower() else ""
        out = self._model.encode([prefix + t for t in texts], normalize_embeddings=True, show_progress_bar=False)
        return [[float(x) for x in row] for row in out]


class OpenAIEmbedder(EmbeddingProvider):
    name = "openai"
    dense_threshold = 0.5  # not calibrated on this corpus yet; tune with GET /api/search
    dense_floor = 0.2

    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None,
                 timeout: float = 20.0) -> None:
        import httpx

        self.api_key = api_key or os.environ["OPENAI_API_KEY"]
        self.base_url = (base_url or os.environ.get("EMBEDDING_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
                         or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.environ.get("EMBEDDING_MODEL") or DEFAULT_OPENAI_MODEL
        self._client = httpx.Client(timeout=timeout)
        self.name = "openai:" + self.model
        self.dim = len(self.embed(["probe"])[0])  # fail fast at start-up (falls back to hashing)

    def embed(self, texts: Sequence[str]) -> list[Vector]:
        out: list[Vector] = []
        for i in range(0, len(texts), 64):
            r = self._client.post(self.base_url + "/embeddings",
                                  json={"model": self.model, "input": list(texts[i:i + 64])},
                                  headers={"Authorization": "Bearer " + self.api_key})
            r.raise_for_status()
            data = sorted(r.json()["data"], key=lambda d: d["index"])
            out += [l2_normalize(d["embedding"]) for d in data]
        return out


class Qwen3Embedder(EmbeddingProvider):
    """Encode passages as written and apply Qwen's retrieval instruction only to queries."""

    name = f"ollama:{QWEN3_MODEL}"
    dim = 1024
    hybrid_semantic_weight = 0.90
    dense_threshold = 0.57
    dense_floor = 0.38

    def __init__(self, base_url: str | None = None) -> None:
        import httpx

        self.url = (base_url or os.environ.get("QWEN_EMBEDDING_URL") or "http://127.0.0.1:11434").rstrip("/")
        self._client = httpx.Client(timeout=httpx.Timeout(90, connect=3), trust_env=False)

    def embed(self, texts: Sequence[str]) -> list[Vector]:
        vectors = []
        for start in range(0, len(texts), 16):
            batch = list(texts[start:start + 16])
            response = self._client.post(self.url + "/api/embed", json={
                "model": QWEN3_MODEL, "input": batch, "truncate": False,
                "keep_alive": "10m", "options": {"num_ctx": 8192},
            })
            response.raise_for_status()
            result = response.json()
            rows = result["embeddings"]
            if result.get("model") != QWEN3_MODEL or len(rows) != len(batch):
                raise ValueError("Ollama returned an unexpected model or embedding count")
            for row in rows:
                if len(row) != self.dim or not all(math.isfinite(value) for value in row) or not any(row):
                    raise ValueError("Ollama returned an invalid Qwen3 embedding")
                vectors.append(l2_normalize(row))
        return vectors

    def embed_one(self, text: str) -> Vector:
        instruction = QWEN3_ENGLISH_QUERY_INSTRUCTION if detect_lang(text) == "en" else QWEN3_QUERY_INSTRUCTION
        return self.embed([f"Instruct: {instruction}\nQuery:{text}"])[0]


def st_model_cached(model_name: str) -> bool:
    if Path(model_name).exists():
        return True
    hub = Path(os.environ.get("HF_HOME", str(Path.home() / ".cache" / "huggingface"))) / "hub"
    short = model_name.split("/")[-1]
    return hub.exists() and any(hub.glob("models--*--%s" % short))


def sentence_transformers_installed() -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec("sentence_transformers") is not None
    except (ImportError, ValueError):
        return False


def get_provider(tokenizer: Tokenizer | None = None) -> EmbeddingProvider:
    choice = (os.environ.get("EMBEDDING_PROVIDER") or "auto").strip().lower()
    if choice == "hashing":
        return HashingEmbedder(tokenizer=tokenizer)
    if choice == "qwen3":
        return Qwen3Embedder()
    try:
        if choice == "openai" or (choice == "auto" and os.environ.get("OPENAI_API_KEY")):
            return OpenAIEmbedder()
        if choice in ("sentence-transformers", "st"):
            return SentenceTransformerEmbedder()
        if choice == "auto" and sentence_transformers_installed():
            model = os.environ.get("EMBEDDING_MODEL") or DEFAULT_ST_MODEL
            if st_model_cached(model):
                return SentenceTransformerEmbedder(model)
    except Exception as exc:  # network down, bad key, missing model ... never block start-up
        log.warning("Embedding provider %r unavailable (%s); falling back to hashing embeddings", choice, exc)
    return HashingEmbedder(tokenizer=tokenizer)
