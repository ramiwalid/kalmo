"""Local sentence embeddings (bge-small, ONNX on CPU). Nothing leaves the machine."""

import tempfile
from collections.abc import Iterable, Iterator
from functools import lru_cache

import numpy as np
from fastembed import TextEmbedding

from app.core.config import BACKEND_DIR, get_settings

# Hosted builds ship the model here (app/scripts/fetch_model.py). Elsewhere it's downloaded on
# first use into the data folder.
BUNDLED = BACKEND_DIR / "model"
MODEL_REPO, MODEL_FILE = "Qdrant/bge-small-en-v1.5-onnx-Q", "model_optimized.onnx"


@lru_cache(maxsize=1)
def _model() -> TextEmbedding:
    name = "BAAI/bge-small-en-v1.5"
    if (BUNDLED / MODEL_FILE).exists():
        # The library creates its cache folder even when it won't use it, and hosts only let an
        # app write to the temp folder.
        tmp = tempfile.gettempdir()
        return TextEmbedding(name, cache_dir=tmp, threads=4, specific_model_path=str(BUNDLED))
    return TextEmbedding(name, cache_dir=str(get_settings().data_dir / "models"), threads=4)


def embed_documents(texts: Iterable[str]) -> Iterator[np.ndarray]:
    yield from _model().embed(texts, batch_size=256)


@lru_cache(maxsize=4096)
def embed_query(text: str) -> np.ndarray:
    return next(iter(_model().query_embed(text)))
