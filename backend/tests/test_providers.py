import numpy as np
import pytest

from app.core.errors import ProviderUnavailable
from app.providers.embeddings import HashEmbedding, get_embedder
from app.providers.llm import get_llm
from app.providers.rerankers import get_reranker


def test_hash_embedding_is_deterministic_normalized_and_lexical():
    e = HashEmbedding()
    a = np.array(e.embed_query("paid vacation days").vectors[0])
    b = np.array(e.embed_query("paid vacation days").vectors[0])
    c = np.array(e.embed_query("laptop disk encryption").vectors[0])
    assert np.allclose(a, b) and a.shape == (384,)
    assert np.linalg.norm(a) == pytest.approx(1.0)
    assert a @ np.array(e.embed_query("vacation days policy").vectors[0]) > a @ c


def test_registry_and_unconfigured_providers():
    assert get_embedder("hash", "feature-hash-v1").dim == 384
    with pytest.raises(ProviderUnavailable):
        get_embedder("openai", "text-embedding-3-small")  # no key in tests
    with pytest.raises(ProviderUnavailable):
        get_embedder("nope", "x")
    with pytest.raises(ProviderUnavailable):
        get_llm("not-a-provider")
    with pytest.raises(ProviderUnavailable):
        get_llm("openai")
    assert get_reranker("none", None) is None
    with pytest.raises(ProviderUnavailable):
        get_reranker("cohere", None)
