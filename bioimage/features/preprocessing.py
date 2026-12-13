"""One deterministic preprocessing path, shared by every method, by indexing and by queries.

EXIF orientation -> grayscale -> percentile 1-99 intensity normalization
-> letterbox to 256x256 (keeps the anatomical proportions) -> float32 in [0, 1].
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

SIZE = 256


def load_grayscale(path: str | Path) -> np.ndarray:
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        if image.mode not in ("I", "F", "I;16", "L"):
            image = image.convert("L")
        array = np.asarray(image, dtype=np.float32)
    if array.ndim != 2 or not np.isfinite(array).all():
        raise ValueError("Невалидно изображение.")
    low, high = np.percentile(array, (1, 99))
    if high - low < 1e-6:
        raise ValueError("Изображението е едноцветно.")
    array = np.clip((array - low) / (high - low), 0, 1)
    image = Image.fromarray(np.uint8(array * 255))
    padded = ImageOps.pad(image, (SIZE, SIZE), method=Image.Resampling.BILINEAR)
    return np.asarray(padded, dtype=np.float32) / 255


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    if (norms < 1e-8).any():
        raise ValueError("Нулев feature вектор.")
    return (vectors / norms).astype(np.float32)
