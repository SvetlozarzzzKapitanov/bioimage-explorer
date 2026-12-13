"""Images for display only: original colors, 16-bit aware, with brightness/contrast.

Nothing here affects retrieval; features always come from bioimage.features.
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from PySide6.QtGui import QImage, QPixmap

MAX_SIDE = 2048


def load_display(path: str | Path) -> np.ndarray:
    """uint8 array, (H, W) for grayscale or (H, W, 3) for color."""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        image.thumbnail((MAX_SIDE, MAX_SIDE))
        if image.mode in ("I", "I;16", "I;16B", "F"):
            array = np.asarray(image, dtype=np.float32)
            low, high = np.percentile(array, (1, 99))
            array = np.clip((array - low) / max(high - low, 1e-6), 0, 1) * 255
            return np.ascontiguousarray(array, dtype=np.uint8)
        if image.mode in ("L", "1"):
            return np.ascontiguousarray(np.asarray(image.convert("L")))
        rgb = np.asarray(image.convert("RGB"))
        if np.array_equal(rgb[..., 0], rgb[..., 1]) and np.array_equal(rgb[..., 1], rgb[..., 2]):
            return np.ascontiguousarray(rgb[..., 0])      # grayscale stored as RGB
        return np.ascontiguousarray(rgb)


def lookup_table(brightness=0, contrast=0) -> np.ndarray:
    """brightness, contrast in [-100, 100]; 0 = unchanged."""
    factor = 2 ** (contrast / 50)                         # 0.25x .. 4x
    values = (np.arange(256, dtype=np.float32) - 128) * factor + 128 + brightness * 1.28
    return np.clip(values, 0, 255).astype(np.uint8)


def to_pixmap(array: np.ndarray, brightness=0, contrast=0) -> QPixmap:
    if brightness or contrast:
        array = np.ascontiguousarray(lookup_table(brightness, contrast)[array])
    height, width = array.shape[:2]
    if array.ndim == 2:
        image = QImage(array.data, width, height, array.strides[0], QImage.Format.Format_Grayscale8)
    else:
        image = QImage(array.data, width, height, array.strides[0], QImage.Format.Format_RGB888)
    return QPixmap.fromImage(image.copy())
