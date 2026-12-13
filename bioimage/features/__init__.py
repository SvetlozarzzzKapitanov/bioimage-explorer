"""Feature extraction methods. Every method gets the same preprocessed image."""
from pathlib import Path

import numpy as np

from .cnn import ResNetImageNetExtractor, XrvDenseNetExtractor, torch_available
from .hog import HogExtractor
from .preprocessing import load_grayscale

_CLASSES = {cls.name: cls for cls in (HogExtractor, XrvDenseNetExtractor, ResNetImageNetExtractor)}
_instances = {}


def available_methods() -> list[str]:
    """Methods that can run in this environment (CNN methods need PyTorch)."""
    return [name for name in _CLASSES if name == "hog" or torch_available()]


def get_extractor(name: str):
    if name not in _CLASSES:
        raise ValueError(f"Непознат метод: {name}")
    if name not in _instances:
        _instances[name] = _CLASSES[name]()
    return _instances[name]


def extract(path: str | Path, method: str = "hog") -> np.ndarray:
    return get_extractor(method).extract_batch([load_grayscale(path)])[0]


__all__ = ["available_methods", "extract", "get_extractor", "load_grayscale"]
