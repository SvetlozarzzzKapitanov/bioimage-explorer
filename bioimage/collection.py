"""Image collections: one folder per body part / modality.

dataset/<id>/collection.json      title, labels, which methods apply
dataset/<id>/gallery/<LABEL>/     the images that are searched
dataset/<id>/queries/<LABEL>/     held-out images (evaluation and demo queries)

Adding a new kind of bioimage needs no code: create the folders and collection.json.
"""
from dataclasses import dataclass, field
from pathlib import Path
import json

from .config import CACHE_DIR, DATASET_ROOT
from .features import available_methods


@dataclass
class Collection:
    id: str
    root: Path
    title: str
    methods: list = field(default_factory=lambda: ["hog"])
    default_method: str = "hog"
    labels: dict = field(default_factory=dict)     # folder name -> display name
    description: str = ""
    source: str = ""
    order: int = 100

    @property
    def gallery(self) -> Path:
        return self.root / "gallery"

    @property
    def queries(self) -> Path:
        return self.root / "queries"

    def cache(self, method, split="gallery", cache_dir=CACHE_DIR) -> Path:
        return Path(cache_dir) / self.id / f"{split}-{method}.npz"

    def label_title(self, label):
        return self.labels.get(label, label) if label else label

    def usable_methods(self):
        available = available_methods()
        return [m for m in self.methods if m in available] or ["hog"]

    def preferred_method(self):
        usable = self.usable_methods()
        return self.default_method if self.default_method in usable else usable[0]

    def known_label(self, path):
        """Label of an image that belongs to this collection (its parent folder), else None."""
        path = Path(path).resolve()
        for root in (self.queries, self.gallery):
            try:
                parts = path.relative_to(root.resolve()).parts
            except ValueError:
                continue
            return parts[0] if len(parts) > 1 else None
        return None


def load_collection(folder) -> Collection:
    folder = Path(folder)
    data = json.loads((folder / "collection.json").read_text(encoding="utf-8"))
    allowed = {"title", "methods", "default_method", "labels", "description", "source", "order"}
    return Collection(id=folder.name, root=folder.resolve(), **{k: v for k, v in data.items() if k in allowed})


def list_collections(root=DATASET_ROOT) -> list[Collection]:
    root = Path(root)
    found = [load_collection(p.parent) for p in sorted(root.glob("*/collection.json"))]
    return sorted(found, key=lambda c: (c.order, c.title))
