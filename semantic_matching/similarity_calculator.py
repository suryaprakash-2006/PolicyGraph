"""Sentence-embedding and fallback cosine similarity calculator for Module 4."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from dataclasses import dataclass
from typing import Any, Optional, Protocol

import numpy as np

logger = logging.getLogger(__name__)


class SentenceEncoderProtocol(Protocol):
    """Structural protocol matching `sentence_transformers.SentenceTransformer`."""

    def encode(
        self,
        sentences: list[str],
        *,
        normalize_embeddings: bool = True,
        show_progress_bar: bool = False,
    ) -> Any:
        """Encode a batch of sentences into a 2D array-like embedding matrix."""


@dataclass(frozen=True)
class SimilarityConfig:
    """Configuration for `SimilarityCalculator`."""

    model_name: str = "all-MiniLM-L6-v2"
    local_files_only: bool = True
    use_fallback_only: bool = False
    fallback_dimensions: int = 512


@dataclass(frozen=True)
class SimilarityScoreResult:
    """Similarity score and method provenance for a single pair of statements."""

    score: float
    method: str
    is_valid: bool


def _deterministic_feature_vector(text: str, dims: int = 512) -> np.ndarray:
    """Compute a deterministic L2-normalized token + char-trigram vector offline."""
    vec = np.zeros(dims, dtype=np.float32)
    cleaned = re.sub(r"\s+", " ", text.lower()).strip()
    if not cleaned:
        return vec

    tokens = re.findall(r"[a-z0-9]+|>=|<=|>|<|=", cleaned)
    for tok in tokens:
        idx = int(hashlib.blake2b(tok.encode("utf-8"), digest_size=4).hexdigest(), 16) % dims
        vec[idx] += 2.0

    # Character 3-grams give smooth lexical overlap for morphological variants.
    padded = f" {cleaned} "
    for i in range(max(0, len(padded) - 2)):
        gram = padded[i : i + 3]
        idx = int(hashlib.blake2b(("g:" + gram).encode("utf-8"), digest_size=4).hexdigest(), 16) % dims
        vec[idx] += 1.0

    norm = float(np.linalg.norm(vec))
    if norm > 0.0:
        vec /= norm
    return vec


class SimilarityCalculator:
    """Computes cosine similarity using cached Sentence Transformers or deterministic fallback."""

    _model_cache: dict[tuple[str, bool], Optional[SentenceEncoderProtocol]] = {}

    def __init__(
        self,
        config: Optional[SimilarityConfig] = None,
        encoder: Optional[SentenceEncoderProtocol] = None,
    ) -> None:
        self.config = config or SimilarityConfig()
        self._injected_encoder = encoder

    def _get_encoder(self) -> Optional[SentenceEncoderProtocol]:
        if self._injected_encoder is not None:
            return self._injected_encoder
        if self.config.use_fallback_only:
            return None

        cache_key = (self.config.model_name, self.config.local_files_only)
        if cache_key in self._model_cache:
            return self._model_cache[cache_key]

        try:
            from sentence_transformers import SentenceTransformer  # type: ignore import-untyped

            model = SentenceTransformer(
                self.config.model_name,
                local_files_only=self.config.local_files_only,
            )
            self._model_cache[cache_key] = model
            return model
        except Exception as exc:  # pragma: no cover - environment dependent
            logger.info(
                "SentenceTransformer '%s' unavailable (%s); using deterministic cosine fallback.",
                self.config.model_name,
                exc,
            )
            self._model_cache[cache_key] = None
            return None

    def encode_batch(self, texts: list[str]) -> tuple[np.ndarray, str]:
        """Encode a batch of statements into L2-normalized vectors."""
        if not texts:
            return np.zeros((0, self.config.fallback_dimensions), dtype=np.float32), (
                "deterministic_fallback"
            )

        cleaned = [t.strip() if isinstance(t, str) else "" for t in texts]
        non_empty_indices = [i for i, t in enumerate(cleaned) if t]

        encoder = self._get_encoder()
        if encoder is not None:
            if not non_empty_indices:
                return np.zeros((len(cleaned), 1), dtype=np.float32), "sentence_transformer"
            non_empty_texts = [cleaned[i] for i in non_empty_indices]
            encoded = np.asarray(
                encoder.encode(
                    non_empty_texts,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                ),
                dtype=np.float32,
            )
            if encoded.ndim == 1:
                encoded = encoded.reshape(1, -1)
            dim = encoded.shape[1]
            full = np.zeros((len(cleaned), dim), dtype=np.float32)
            for src_idx, dst_idx in enumerate(non_empty_indices):
                vec = encoded[src_idx]
                norm = float(np.linalg.norm(vec))
                full[dst_idx] = (vec / norm) if norm > 0.0 else vec
            return full, "sentence_transformer"

        matrix = np.vstack(
            [_deterministic_feature_vector(t, self.config.fallback_dimensions) for t in cleaned]
        )
        return matrix, "deterministic_fallback"

    def compute_similarity(self, text_a: str, text_b: str) -> SimilarityScoreResult:
        """Compute cosine similarity between two statements safely."""
        if not isinstance(text_a, str) or not isinstance(text_b, str):
            return SimilarityScoreResult(score=0.0, method="invalid_input", is_valid=False)
        if not text_a.strip() or not text_b.strip():
            return SimilarityScoreResult(score=0.0, method="empty_input", is_valid=False)

        matrix, method = self.encode_batch([text_a, text_b])
        dot = float(np.dot(matrix[0], matrix[1]))
        if math.isnan(dot):
            dot = 0.0
        clamped = max(0.0, min(1.0, dot))
        return SimilarityScoreResult(score=round(clamped, 6), method=method, is_valid=True)

    def compute_similarity_matrix(
        self,
        texts_a: list[str],
        texts_b: list[str],
    ) -> tuple[np.ndarray, str]:
        """Compute pairwise cosine similarity matrix of shape (len(texts_a), len(texts_b))."""
        if not texts_a or not texts_b:
            return np.zeros((len(texts_a), len(texts_b)), dtype=np.float32), "empty_input"

        combined = texts_a + texts_b
        vectors, method = self.encode_batch(combined)
        vecs_a = vectors[: len(texts_a)]
        vecs_b = vectors[len(texts_a) :]
        sim = np.matmul(vecs_a, vecs_b.T)
        sim = np.clip(sim, 0.0, 1.0)
        return sim, method
