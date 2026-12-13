"""Histogram of Oriented Gradients: hand-crafted edge/shape descriptor, no training."""
import numpy as np
from skimage.feature import hog

from .preprocessing import l2_normalize


class HogExtractor:
    name = "hog"
    title = "HOG"
    # 256 px / 16 px per cell = 16 cells -> 15x15 blocks of 2x2 cells x 9 orientations
    dim = 15 * 15 * 2 * 2 * 9
    spec = "hog-v1:pre-v1:9:16:2:L2-Hys"
    batch_size = 1

    def extract_batch(self, images: list[np.ndarray]) -> np.ndarray:
        vectors = np.stack([
            hog(image, orientations=9, pixels_per_cell=(16, 16),
                cells_per_block=(2, 2), block_norm="L2-Hys")
            for image in images
        ]).astype(np.float32)
        return l2_normalize(vectors)
