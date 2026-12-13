"""An index of one image folder for one method, kept up to date in a cache file."""
from pathlib import Path

from .index import ImageIndex


def refresh_library(method, root, cache, progress=lambda *_: None, cancelled=lambda: False):
    root, cache = Path(root), Path(cache)
    previous, warning = None, None
    if cache.exists():
        try:
            previous = ImageIndex.load(cache, root)
        except Exception as error:
            warning = f"Кешът е невалиден и е създаден отново: {error}"
    index = ImageIndex.refresh(root, method, previous, progress, cancelled)
    if previous is None or previous.records != index.records or index.stats["computed"]:
        index.save(cache)
    if warning:
        index.warnings.insert(0, warning)
    return index
