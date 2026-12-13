"""Retrieval quality: Precision@K on held-out queries against the gallery.

A retrieved image is "relevant" when its dataset label equals the query's label.
This measures retrieval, not diagnostic accuracy.
"""
from collections import Counter
from pathlib import Path
import time

import numpy as np


def precision_at_k(gallery, queries, ks=(1, 5, 10)):
    """gallery, queries: ImageIndex objects of the same method (queries are not in the gallery)."""
    if gallery.method != queries.method:
        raise ValueError("Галерията и заявките трябва да са със същия метод.")
    labels = np.array([r.label for r in gallery.records])
    scores = queries.features @ gallery.features.T                  # cosine similarity matrix
    order = np.argsort(-scores, axis=1, kind="stable")[:, :max(ks)]
    hits = labels[order] == np.array([r.label for r in queries.records])[:, None]
    shares = Counter(labels)
    per_label = {}
    for label in sorted({r.label for r in queries.records}):
        rows = [i for i, r in enumerate(queries.records) if r.label == label]
        per_label[label] = {"queries": len(rows),
                            "random_baseline": shares[label] / len(labels),
                            **{f"P@{k}": float(hits[rows, :k].mean()) for k in ks}}
    macro = {f"P@{k}": float(np.mean([v[f"P@{k}"] for v in per_label.values()])) for k in ks}
    macro["random_baseline"] = float(np.mean([v["random_baseline"] for v in per_label.values()]))
    return {"per_label": per_label, "macro": macro,
            "max_query_gallery_similarity": float(scores.max()),
            "near_duplicates_over_0.99": int((scores.max(axis=1) > 0.99).sum())}


def per_query_precision(gallery, queries, k=5):
    """P@k of every query, in the order of queries.records."""
    labels = np.array([r.label for r in gallery.records])
    order = np.argsort(-(queries.features @ gallery.features.T), axis=1, kind="stable")[:, :k]
    return (labels[order] == np.array([r.label for r in queries.records])[:, None]).mean(axis=1)


def paired_bootstrap(a, b, query_labels, n=2000, seed=42):
    """95% interval for macro P@k(b) - macro P@k(a) on the same queries, resampled within each label."""
    rng = np.random.default_rng(seed)
    query_labels = np.asarray(query_labels)
    groups = [np.flatnonzero(query_labels == label) for label in np.unique(query_labels)]
    diff = np.asarray(b) - np.asarray(a)
    observed = float(np.mean([diff[g].mean() for g in groups]))
    samples = [np.mean([diff[rng.choice(g, len(g))].mean() for g in groups]) for _ in range(n)]
    low, high = np.percentile(samples, (2.5, 97.5))
    return {"difference": observed, "ci95": [float(low), float(high)]}


def query_time(gallery, query_paths, top_n=10):
    """Mean wall time of a full search from an image file: preprocessing + features + ranking."""
    query_paths = list(query_paths)
    if not query_paths:
        return None
    gallery.search(query_paths[0], top_n)   # warm-up (model loading is not a per-query cost)
    start = time.perf_counter()
    for path in query_paths:
        gallery.search(path, top_n)
    return (time.perf_counter() - start) / len(query_paths)


def sample_paths(index, n=30, seed=42):
    rng = np.random.default_rng(seed)
    chosen = rng.choice(len(index.records), size=min(n, len(index.records)), replace=False)
    return [Path(index.absolute(index.records[i])) for i in sorted(chosen)]
