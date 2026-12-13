import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PIL import Image


@pytest.fixture
def dataset(tmp_path):
    """gallery/<label>/image.png with two clearly different patterns, plus an external query."""
    y, x = np.mgrid[:128, :128]
    gallery = tmp_path / "gallery"
    for label, pattern in [("stripes", (x // 8 % 2) * 255),
                           ("rings", ((x - 64) ** 2 + (y - 64) ** 2 < 900) * 255)]:
        folder = gallery / label
        folder.mkdir(parents=True)
        Image.fromarray(pattern.astype("uint8")).save(folder / "image.png")
    query = tmp_path / "query.png"
    Image.fromarray(((x // 8 % 2) * 255).astype("uint8")).save(query)
    return gallery, query


@pytest.fixture
def collections(tmp_path, dataset):
    """dataset/<demo>/ with collection.json, gallery (2 images) and queries (1 image)."""
    import json
    import shutil
    gallery, query = dataset
    root = tmp_path / "collections"
    demo = root / "demo"
    shutil.copytree(gallery, demo / "gallery")
    (demo / "queries" / "stripes").mkdir(parents=True)
    shutil.copy(query, demo / "queries" / "stripes" / "q.png")
    (demo / "collection.json").write_text(json.dumps({
        "title": "Демо", "order": 1, "methods": ["hog"], "default_method": "hog",
        "labels": {"stripes": "Ивици", "rings": "Кръгове"}}), encoding="utf-8")
    other = root / "other"
    shutil.copytree(gallery, other / "gallery")
    (other / "collection.json").write_text(json.dumps({"title": "Друга", "order": 5}), encoding="utf-8")
    return root
