"""Compare the feature extraction methods of every collection on its gallery/queries split.

Run from the project folder:  python -m scripts.evaluate [--collections chest_xray organs_ct]
Writes docs/evaluation.json and docs/EVALUATION.md. The gallery caches are the same
files the application uses, so the app starts instantly afterwards.
"""
import argparse
import json
import platform
import sys
import time

from bioimage.collection import list_collections
from bioimage.config import PROJECT_ROOT
from bioimage.evaluation import (paired_bootstrap, per_query_precision, precision_at_k,
                                 query_time, sample_paths)
from bioimage.features import get_extractor
from bioimage.library import refresh_library


def progress_printer(title):
    state = {"last": -1}

    def report(done, total):
        percent = int(100 * done / total) if total else 100
        if percent != state["last"] and (percent % 5 == 0 or done == total):
            state["last"] = percent
            print(f"\r  {title}: {done}/{total} ({percent}%)", end="", flush=True)
    return report


def evaluate_collection(collection, timing_queries=30):
    results, per_query = {}, {}
    for method in collection.usable_methods():
        extractor = get_extractor(method)
        print(f"\n== {collection.title}: {extractor.title}, {extractor.dim} признака")
        start = time.perf_counter()
        gallery = refresh_library(method, collection.gallery, collection.cache(method),
                                  progress_printer("галерия"))
        computed, index_seconds = gallery.stats["computed"], time.perf_counter() - start
        print()
        queries = refresh_library(method, collection.queries, collection.cache(method, "queries"),
                                  progress_printer("заявки"))
        print()
        metrics = precision_at_k(gallery, queries)
        metrics.update(gallery_images=len(gallery.records), query_images=len(queries.records),
                       feature_dim=extractor.dim)
        if computed:
            metrics["indexing_seconds_per_image"] = index_seconds / computed
        metrics["query_seconds"] = query_time(gallery, sample_paths(queries, timing_queries))
        results[method] = metrics
        per_query[method] = (per_query_precision(gallery, queries), [r.label for r in queries.records],
                             [r.path for r in queries.records])
        m = metrics["macro"]
        print(f"  macro P@1={m['P@1']:.3f}  P@5={m['P@5']:.3f}  P@10={m['P@10']:.3f}  "
              f"(случаен избор {m['random_baseline']:.3f}) · {1000 * metrics['query_seconds']:.0f} ms/заявка")
    comparisons = {}
    names = list(per_query)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if per_query[a][2] == per_query[b][2]:
                comparisons[f"{b} - {a}"] = paired_bootstrap(per_query[a][0], per_query[b][0], per_query[a][1])
    return {"title": collection.title, "labels": collection.labels, "methods": results,
            "macro_P@5_differences": comparisons}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collections", nargs="*", help="ids (default: all)")
    parser.add_argument("--timing-queries", type=int, default=30)
    args = parser.parse_args()
    collections = [c for c in list_collections() if not args.collections or c.id in args.collections]
    if not collections:
        sys.exit("Няма колекции в dataset/.")
    docs = PROJECT_ROOT / "docs"
    docs.mkdir(exist_ok=True)
    path = docs / "evaluation.json"
    report = {"collections": {}}
    if path.exists():
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            report.setdefault("collections", {})
        except ValueError:
            pass
    existing = {c.id for c in list_collections()}
    report["collections"] = {k: v for k, v in report["collections"].items() if k in existing}
    for collection in collections:
        report["collections"][collection.id] = evaluate_collection(collection, args.timing_queries)
    report.update(date=time.strftime("%Y-%m-%d %H:%M"), python=platform.python_version(),
                  machine=platform.processor() or platform.machine())
    report.pop("methods", None)                      # v1.0 single-collection format
    report.pop("macro_P@5_differences", None)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (docs / "EVALUATION.md").write_text(markdown(report), encoding="utf-8")
    print(f"\nЗаписано: {docs / 'EVALUATION.md'}")


def markdown(report):
    lines = ["# Сравнение на методите", "",
             f"Дата: {report['date']} · Python {report['python']} · {report['machine']}", "",
             "Заявките (`queries`) не присъстват в галерията (`gallery`) и са от други пациенти. "
             "Релевантен резултат = същия етикет като заявката. Това е оценка на търсенето, "
             "не на диагностична точност.", "",
             "Macro = средно между етикетите, за да не доминира по-големият клас. „Случаен избор“ = "
             "делът на етикета в галерията (очакваната P@K при случайно подреждане)."]
    for collection in report["collections"].values():
        names = collection.get("labels", {})
        methods = collection["methods"]
        lines += ["", f"## {collection['title']}", "",
                  "| Метод | Размер | Macro P@1 | Macro P@5 | Macro P@10 | Случаен избор | Време / заявка |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for method, r in methods.items():
            m = r["macro"]
            lines.append(f"| {get_extractor(method).title} | {r['feature_dim']} | {m['P@1']:.3f} | "
                         f"{m['P@5']:.3f} | {m['P@10']:.3f} | {m['random_baseline']:.3f} | "
                         f"{1000 * r['query_seconds']:.0f} ms |")
        first = next(iter(methods.values()))
        lines += ["", f"Галерия: {first['gallery_images']} изображения · заявки: {first['query_images']}.", "",
                  "| Метод | Етикет | Заявки | P@1 | P@5 | P@10 | Случаен избор |",
                  "|---|---|---:|---:|---:|---:|---:|"]
        for method, r in methods.items():
            for label, v in r["per_label"].items():
                lines.append(f"| {get_extractor(method).title} | {names.get(label, label)} | {v['queries']} | "
                             f"{v['P@1']:.3f} | {v['P@5']:.3f} | {v['P@10']:.3f} | {v['random_baseline']:.3f} |")
        if collection.get("macro_P@5_differences"):
            lines += ["", "Разлики (macro P@5, същите заявки):", "",
                      "| Сравнение | Разлика | 95% интервал (bootstrap) |", "|---|---:|---:|"]
            for name, c in collection["macro_P@5_differences"].items():
                b, a = name.split(" - ")
                low, high = c["ci95"]
                lines.append(f"| {get_extractor(b).title} − {get_extractor(a).title} | {c['difference']:+.3f} "
                             f"| [{low:+.3f}, {high:+.3f}] |")
            lines += ["", "Интервалът е от 2000 повторни извадки от заявките (отделно за всеки етикет). "
                      "Ако не съдържа 0, разликата едва ли се дължи само на конкретната извадка от заявки."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
