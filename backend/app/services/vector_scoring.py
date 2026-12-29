import json
from collections import OrderedDict
from dataclasses import dataclass
from sys import getsizeof
from threading import Lock

import numpy as np

_CACHE_BYTES = 64 * 1024 * 1024
_CACHE_ENTRIES = 8
CorpusKey = tuple[str, str]


@dataclass(frozen=True)
class _Corpus:
    source: tuple[str | None, ...]
    dimensions: int
    positions: np.ndarray
    matrix: np.ndarray
    size: int

    @classmethod
    def decode(cls, source: tuple[str | None, ...], dimensions: int) -> "_Corpus":
        positions: list[int] = []
        vectors: list[np.ndarray] = []
        for index, serialized in enumerate(source):
            if not serialized:
                continue
            try:
                vector = np.asarray(json.loads(serialized), dtype=np.float32)
            except (TypeError, ValueError, OverflowError):
                continue
            if vector.shape == (dimensions,) and np.isfinite(vector).all():
                vectors.append(vector)
                positions.append(index)
        matrix = np.stack(vectors) if vectors else np.empty((0, dimensions), dtype=np.float32)
        indices = np.asarray(positions, dtype=np.intp)
        size = matrix.nbytes + indices.nbytes + getsizeof(source) + sum(
            getsizeof(value) for value in source if value is not None
        )
        return cls(source, dimensions, indices, matrix, size)


class VectorScorer:
    """Cache decoded SQLite vectors, keyed by corpus and the exact row snapshot."""

    def __init__(self) -> None:
        self._cache: OrderedDict[CorpusKey, _Corpus] = OrderedDict()
        self._size = 0
        self._lock = Lock()

    def _corpus(
        self, key: CorpusKey | None, source: tuple[str | None, ...], dimensions: int,
    ) -> _Corpus:
        if key is None:
            return _Corpus.decode(source, dimensions)
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None and cached.dimensions == dimensions and cached.source == source:
                self._cache.move_to_end(key)
                return cached

        # Decode outside the lock. A request always scores its own SQLite rows,
        # even if another thread caches a different snapshot in the meantime.
        corpus = _Corpus.decode(source, dimensions)
        with self._lock:
            previous = self._cache.pop(key, None)
            if previous is not None:
                self._size -= previous.size
            if corpus.size <= _CACHE_BYTES:
                self._cache[key] = corpus
                self._size += corpus.size
                while self._size > _CACHE_BYTES or len(self._cache) > _CACHE_ENTRIES:
                    _, evicted = self._cache.popitem(last=False)
                    self._size -= evicted.size
        return corpus

    def score(
        self, key: CorpusKey | None, query: list[float] | None, vectors: tuple[str | None, ...],
    ) -> list[float | None]:
        """Return aligned cosine scores, with None for unavailable vectors."""
        scores: list[float | None] = [None] * len(vectors)
        if not query or not vectors:
            return scores
        query_vector = np.asarray(query, dtype=np.float32)
        if query_vector.ndim != 1 or not np.isfinite(query_vector).all():
            return scores
        corpus = self._corpus(key, vectors, len(query))
        # A row-wise contraction avoids BLAS thread startup for small corpora.
        similarities = np.einsum("ij,j->i", corpus.matrix, query_vector)
        for index, score in zip(corpus.positions.tolist(), similarities.tolist()):
            scores[index] = score
        return scores


vector_scorer = VectorScorer()
