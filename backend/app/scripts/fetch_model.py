"""Save the search model as plain files in backend/model, to ship with the app.

python -m app.scripts.fetch_model
"""

import shutil
import tempfile
from pathlib import Path

from huggingface_hub import snapshot_download

from app.services.embeddings import BUNDLED, MODEL_FILE, MODEL_REPO


def main() -> None:
    if (BUNDLED / MODEL_FILE).exists():
        print(f"Search model already in {BUNDLED}")
        return
    with tempfile.TemporaryDirectory() as tmp:
        source = snapshot_download(MODEL_REPO, cache_dir=tmp, allow_patterns=["*.json", MODEL_FILE])
        BUNDLED.mkdir(parents=True, exist_ok=True)
        files = sorted(Path(source).iterdir(), key=lambda f: f.name == MODEL_FILE)  # model last
        for file in files:
            shutil.copyfile(file, BUNDLED / file.name)  # follows the cache's links
    print(f"Search model saved in {BUNDLED}")


if __name__ == "__main__":
    main()
