import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image

from bioimage.features import extract, get_extractor
from bioimage.index import ImageIndex
from bioimage.library import refresh_library


def test_identical_content_ranks_first(dataset):
    gallery, query = dataset
    index = ImageIndex.refresh(gallery, "hog")
    results = index.search(query, 10)
    assert [m.record.label for m in results] == ["stripes", "rings"]
    assert results[0].score == pytest.approx(1, abs=1e-5)
    assert results[0].score > results[1].score


def test_query_from_gallery_is_excluded(dataset):
    gallery, _ = dataset
    index = ImageIndex.refresh(gallery, "hog")
    results = index.search(gallery / "stripes" / "image.png", 10)
    assert [m.record.label for m in results] == ["rings"]


def test_label_filter_before_top_k_and_bounds(dataset):
    gallery, query = dataset
    index = ImageIndex.refresh(gallery, "hog")
    assert index.search(query, 1, "rings")[0].record.label == "rings"
    assert index.search(query, 10, "missing") == []
    with pytest.raises(ValueError):
        index.search(query, 0)


def test_cosine_equals_dot_product_of_normalized_vectors(dataset):
    gallery, query = dataset
    index = ImageIndex.refresh(gallery, "hog")
    q = extract(query, "hog")
    for i, record in enumerate(index.records):
        v = index.features[i]
        cosine = float(q @ v / (np.linalg.norm(q) * np.linalg.norm(v)))
        match = next(m for m in index.search(query, 10) if m.record == record)
        assert match.score == pytest.approx(cosine, abs=1e-5)


def test_only_new_or_changed_images_are_extracted(dataset):
    gallery, query = dataset
    first = ImageIndex.refresh(gallery, "hog")
    hog = get_extractor("hog")
    with patch.object(hog, "extract_batch", wraps=hog.extract_batch) as spy:
        second = ImageIndex.refresh(gallery, "hog", first)
        assert spy.call_count == 0
        assert second.stats == {"computed": 0, "reused": 2, "removed": 0}
        Image.open(query).transpose(Image.Transpose.ROTATE_90).save(gallery / "rings" / "new.png")
        (gallery / "stripes" / "image.png").unlink()
        third = ImageIndex.refresh(gallery, "hog", second)
        assert spy.call_count == 1
        assert third.stats == {"computed": 1, "reused": 1, "removed": 1}


def test_cache_roundtrip_reuse_and_recovery(dataset, tmp_path):
    gallery, _ = dataset
    cache = tmp_path / "cache" / "gallery-hog.npz"
    first = refresh_library("hog", gallery, cache)
    mtime = cache.stat().st_mtime_ns
    hog = get_extractor("hog")
    with patch.object(hog, "extract_batch", side_effect=AssertionError("must reuse")):
        second = refresh_library("hog", gallery, cache)
    assert second.records == first.records
    np.testing.assert_array_equal(second.features, first.features)
    assert cache.stat().st_mtime_ns == mtime
    cache.write_bytes(b"corrupt")
    assert refresh_library("hog", gallery, cache).warnings


def test_cache_survives_moving_the_project(dataset, tmp_path):
    gallery, _ = dataset
    cache = tmp_path / "gallery-hog.npz"
    refresh_library("hog", gallery, cache)
    moved = tmp_path / "moved"
    gallery.rename(moved)
    hog = get_extractor("hog")
    with patch.object(hog, "extract_batch", side_effect=AssertionError("must reuse")):
        index = refresh_library("hog", moved, cache)
    assert index.stats["reused"] == 2


def test_corrupt_and_constant_files_skipped(dataset):
    gallery, _ = dataset
    (gallery / "rings" / "bad.png").write_bytes(b"not an image")
    Image.new("L", (128, 128), 0).save(gallery / "rings" / "constant.png")
    index = ImageIndex.refresh(gallery, "hog")
    assert len(index.records) == 2 and len(index.warnings) == 2
    with pytest.raises(InterruptedError):
        ImageIndex.refresh(gallery, "hog", cancelled=lambda: True)


def test_16bit_input(tmp_path):
    array = np.tile(np.arange(256, dtype=np.uint16) * 200, (256, 1))
    Image.fromarray(array).save(tmp_path / "16bit.png")
    vector = extract(tmp_path / "16bit.png", "hog")
    assert vector.shape == (8100,) and np.linalg.norm(vector) == pytest.approx(1)


def test_incompatible_cache_rejected(dataset, tmp_path):
    gallery, _ = dataset
    index = ImageIndex.refresh(gallery, "hog")
    path = tmp_path / "wrong.npz"
    np.savez(path, metadata=json.dumps({"version": 1}), features=index.features)
    with pytest.raises(ValueError, match="Несъвместим"):
        ImageIndex.load(path, gallery)
    with pytest.raises(ValueError, match="Невалиден"):
        ImageIndex(gallery, "hog", index.records, np.zeros_like(index.features))
