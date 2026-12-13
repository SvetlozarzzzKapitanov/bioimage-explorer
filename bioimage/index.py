"""Feature index: precomputed, L2-normalized vectors and exact cosine nearest-neighbor search."""
from dataclasses import asdict, dataclass
from pathlib import Path
import json
import os
import tempfile

import numpy as np

from .dataset import Record, discover
from .features import get_extractor, load_grayscale

VERSION = 3


@dataclass(frozen=True)
class Match:
    record: Record
    score: float
    path: str           # absolute path, for display


class ImageIndex:
    def __init__(self, root, method: str, records: list[Record], features: np.ndarray, warnings=None):
        extractor = get_extractor(method)
        if (features.shape != (len(records), extractor.dim) or not np.isfinite(features).all()
                or (len(records) and not np.allclose(np.linalg.norm(features, axis=1), 1, atol=1e-3))):
            raise ValueError("Невалиден индекс за метода " + method)
        self.root = Path(root).resolve()
        self.method = method
        self.records = records
        self.features = features.astype(np.float32)
        self.warnings = warnings or []
        self.stats = {}

    def absolute(self, record: Record) -> Path:
        return self.root / record.path

    # ---------- indexing ----------
    @classmethod
    def refresh(cls, root, method="hog", previous=None, progress=lambda *_: None, cancelled=lambda: False):
        """Reuse vectors of unchanged files, extract only new/changed ones, drop deleted ones."""
        root = Path(root).resolve()
        extractor = get_extractor(method)
        records = discover(root)
        old = {}
        if previous is not None and previous.method == method:
            old = {r.path: (r, previous.features[i]) for i, r in enumerate(previous.records)}
        vectors = [None] * len(records)
        todo = []
        for i, record in enumerate(records):
            cached = old.get(record.path)
            if cached and (cached[0].size, cached[0].modified_ns) == (record.size, record.modified_ns):
                vectors[i] = cached[1]
            else:
                todo.append(i)
        warnings = []
        done = len(records) - len(todo)
        progress(done, len(records))
        for start in range(0, len(todo), extractor.batch_size):
            if cancelled():
                raise InterruptedError("Операцията е прекратена.")
            images, positions = [], []
            for i in todo[start:start + extractor.batch_size]:
                try:
                    images.append(load_grayscale(root / records[i].path))
                    positions.append(i)
                except (OSError, ValueError) as error:
                    warnings.append(f"{records[i].path}: {error}")
            if images:
                for i, vector in zip(positions, extractor.extract_batch(images)):
                    vectors[i] = vector
            done += len(todo[start:start + extractor.batch_size])
            progress(done, len(records))
        keep = [i for i, v in enumerate(vectors) if v is not None]
        features = np.stack([vectors[i] for i in keep]) if keep else np.empty((0, extractor.dim), np.float32)
        index = cls(root, method, [records[i] for i in keep], features, warnings)
        index.stats = {"reused": len(records) - len(todo), "computed": len(todo) - len(warnings),
                       "removed": len(set(old) - {r.path for r in records})}
        return index

    # ---------- persistence (no pickle) ----------
    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        metadata = json.dumps({"version": VERSION, "method": self.method,
                               "spec": get_extractor(self.method).spec,
                               "records": [asdict(r) for r in self.records]}, ensure_ascii=False)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".npz", delete=False) as stream:
                temporary = stream.name
                np.savez_compressed(stream, metadata=metadata, features=self.features)
            os.replace(temporary, path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)

    @classmethod
    def load(cls, path, root):
        with np.load(path, allow_pickle=False) as archive:
            metadata = json.loads(str(archive["metadata"]))
            method = metadata.get("method")
            if (metadata.get("version") != VERSION or method is None
                    or metadata.get("spec") != get_extractor(method).spec):
                raise ValueError("Несъвместим кеш.")
            return cls(root, method, [Record(**row) for row in metadata["records"]], archive["features"])

    # ---------- retrieval ----------
    def query_vector(self, query) -> np.ndarray:
        return get_extractor(self.method).extract_batch([load_grayscale(query)])[0]

    def rank(self, vector: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Cosine similarity = dot product of L2-normalized vectors; stable descending sort."""
        scores = np.clip(self.features @ vector, -1, 1)
        return np.argsort(-scores, kind="stable"), scores

    def search(self, query, top_n=10, label=None):
        if top_n < 1:
            raise ValueError("Top-N трябва да е положително число.")
        query = Path(query).resolve()
        order, scores = self.rank(self.query_vector(query))
        results = []
        for i in order:
            record = self.records[int(i)]
            path = self.absolute(record)
            if path == query or (label and record.label != label):
                continue
            results.append(Match(record, float(scores[i]), str(path)))
            if len(results) == top_n:
                break
        return results
