import logging
import threading
from typing import Optional

import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Sentence-transformers embeddings (normalized, so dot product = cosine)."""

    def __init__(self, model_name: str = ""):
        self.model_name = model_name or settings.embedding_model
        self._model = None
        self._lock = threading.Lock()
        self._warned = False

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer
                    self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed(self, text: str) -> list[float]:
        vec = self._get_model().encode(text, normalize_embeddings=True)
        return vec.tolist()

    def try_embed(self, text: str) -> Optional[list[float]]:
        """Like `embed`, but returns None when the model is unavailable
        (not installed, or offline on first download) instead of raising.
        Memory still works then, ranked by importance only."""
        try:
            return self.embed(text)
        except Exception as exc:
            if not self._warned:
                self._warned = True
                logger.warning(
                    "Embedding model %r unavailable (%s); memories are ranked by importance only.",
                    self.model_name, exc,
                )
            return None

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        vecs = self._get_model().encode(texts, normalize_embeddings=True)
        return [v.tolist() for v in vecs]

    def similarity(self, a: list[float], b: list[float]) -> float:
        """Cosine similarity in [-1, 1] for normalized vectors."""
        a_arr = np.asarray(a, dtype=np.float32)
        b_arr = np.asarray(b, dtype=np.float32)
        return float(np.dot(a_arr, b_arr))


embedding_service = EmbeddingService()
