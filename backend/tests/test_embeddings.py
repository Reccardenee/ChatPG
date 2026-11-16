"""Tests against the real sentence-transformers model (downloads ~90 MB).

Run with: pytest -m slow
"""
import pytest

from app.services.embeddings import embedding_service

pytestmark = pytest.mark.slow


def test_embed_returns_384_dimensions():
    vec = embedding_service.embed("test query")
    assert len(vec) == 384


def test_embed_batch():
    vecs = embedding_service.embed_batch(["hello", "world"])
    assert len(vecs) == 2
    assert len(vecs[0]) == 384


def test_similarity_identical():
    vec = embedding_service.embed("same text")
    sim = embedding_service.similarity(vec, vec)
    assert abs(sim - 1.0) < 0.001


def test_similarity_is_cosine_range():
    a = embedding_service.embed("hello world")
    b = embedding_service.embed("goodbye moon")
    sim = embedding_service.similarity(a, b)
    assert -1.0 <= sim <= 1.0


def test_related_texts_are_closer():
    dragon = embedding_service.embed("The knight fought a fire-breathing dragon")
    wyrm = embedding_service.embed("A battle against a huge winged wyrm")
    tax = embedding_service.embed("Quarterly tax filing deadlines")
    assert embedding_service.similarity(dragon, wyrm) > embedding_service.similarity(dragon, tax)
