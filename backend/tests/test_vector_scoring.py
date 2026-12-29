import json

import numpy as np
import pytest

from app.services.embeddings import embedding_service
from app.services.vector_scoring import VectorScorer


def test_batch_scores_match_scalar_cosine():
    rng = np.random.default_rng(42)
    vectors = rng.normal(size=(64, 384))
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    query = vectors[0].tolist()
    encoded = tuple(json.dumps(vector.tolist()) for vector in vectors)

    scores = VectorScorer().score(("memory", "keeper"), query, encoded)
    expected = [embedding_service.similarity(query, vector.tolist()) for vector in vectors]

    assert scores == pytest.approx(expected, abs=2e-7)
    assert sorted(range(len(scores)), key=scores.__getitem__) == sorted(
        range(len(expected)), key=expected.__getitem__,
    )


def test_warm_cache_reuses_vectors_and_reads_edits_and_reordered_rows(monkeypatch):
    scorer = VectorScorer()
    key = ("lore", "keeper")
    first, second = "[1,0]", "[0,1]"
    original = json.loads
    decoded = []

    def track_decode(text):
        decoded.append(text)
        return original(text)

    monkeypatch.setattr(json, "loads", track_decode)
    assert scorer.score(key, [1, 0], (first, second)) == [1, 0]
    assert scorer.score(key, [0, 1], (first, second)) == [0, 1]
    assert decoded == [first, second]
    assert scorer.score(key, [1, 0], (second, first)) == [0, 1]
    assert scorer.score(key, [1, 0], ("[-1,0]",)) == [-1]
    assert scorer.score(key, [1, 0], ("[1,0]",)) == [1]


def test_missing_malformed_and_incompatible_vectors_have_no_score():
    scorer = VectorScorer()
    key = ("memory", "keeper")
    assert scorer.score(key, [1, 0], (None, "bad json", "[1]", "[NaN,0]", "[0,1]")) == [
        None, None, None, None, 0,
    ]
