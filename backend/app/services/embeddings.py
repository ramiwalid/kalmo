"""Local sentence embeddings (bge-small, ONNX on CPU). Nothing leaves the machine."""

from collections.abc import Iterable, Iterator
from functools import lru_cache

import numpy as np
from fastembed import TextEmbedding

from app.core.config import get_settings


@lru_cache(maxsize=1)
def _model() -> TextEmbedding:
    settings = get_settings()
    return TextEmbedding(
        settings.embedding_model, cache_dir=str(settings.data_dir / "models"), threads=4
    )


def embed_documents(texts: Iterable[str]) -> Iterator[np.ndarray]:
    yield from _model().embed(texts, batch_size=256)


@lru_cache(maxsize=4096)
def embed_query(text: str) -> np.ndarray:
    return next(iter(_model().query_embed(text)))


def warm_up() -> None:
    embed_query("warm up")
