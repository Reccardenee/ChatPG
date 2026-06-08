from app.services.embeddings import embedding_service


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


def test_similarity_different():
    a = embedding_service.embed("hello world")
    b = embedding_service.embed("goodbye moon")
    sim = embedding_service.similarity(a, b)
    assert 0.0 <= sim <= 1.0
