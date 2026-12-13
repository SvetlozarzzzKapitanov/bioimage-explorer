"""Chest X-ray collection: re-split the Kermany dataset into gallery/queries, 80/20, by patient.

The original train/test/val folders (89% / 11% / 0.3%) are merged, exact duplicate
files are set aside, and every patient is assigned to exactly one side, so a query
is never matched against another image of the same patient.

    python -m scripts.prepare_chest_xray            # show what would happen
    python -m scripts.prepare_chest_xray --apply    # move the files

Source:  dataset/kermany/{train,test,val}/<LABEL>/*.jpeg  (the unpacked "chest_xray" download)
Result:  dataset/chest_xray/gallery/<LABEL>/, queries/<LABEL>/, excluded/ (duplicates),
         split.csv (the original path of every file, so the move can be undone), collection.json
"""
import argparse
import csv
import json
import hashlib
import random
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

from bioimage.config import DATASET_ROOT, SUPPORTED

COLLECTION = {
    "title": "Гръдни рентгенографии",
    "description": "Детски гръдни рентгенографии (Kermany et al., 2018), норма или пневмония.",
    "source": "https://data.mendeley.com/datasets/rscbjbr9sj/2",
    "methods": ["densenet121-xrv", "resnet50-imagenet", "hog"],
    "default_method": "densenet121-xrv",
    "labels": {"NORMAL": "Норма", "PNEUMONIA": "Пневмония"},
    "order": 1,
}
QUERY_SHARE = 0.20
SEED = 42


def patient_id(filename: str) -> str:
    """Kermany file names: person<ID>_bacteria_<n>.jpeg, [NORMAL2-]IM-<ID>-<n>.jpeg.

    The same ID in different original folders is treated as the same patient. If it
    is a different person, keeping them together costs nothing; if it is the same
    person, splitting them would leak that patient into both sides.
    """
    match = re.match(r"person(\d+)_", filename)
    if match:
        return f"person{int(match.group(1))}"
    match = re.match(r"(?:NORMAL2-)?IM-(\d+)-", filename)
    if match:
        return f"IM-{int(match.group(1))}"
    return Path(filename).stem


def sha1(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def plan(source: Path, query_share=QUERY_SHARE, seed=SEED):
    files = sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED)
    rows, seen = [], {}
    for path in files:
        digest = sha1(path)
        row = {"original": path.relative_to(source.parent).as_posix(), "label": path.parent.name,
               "patient": patient_id(path.name), "sha1": digest, "source": path}
        if digest in seen:
            row["split"] = "excluded"
            row["note"] = "duplicate of " + seen[digest]
        else:
            seen[digest] = row["original"]
            row["note"] = ""
        rows.append(row)

    # Stratified group split: per label, whole patients go to queries until ~20% of that label's images.
    rng = random.Random(seed)
    by_label = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if "split" not in row:
            by_label[row["label"]][row["patient"]].append(row)
    for label, patients in sorted(by_label.items()):
        ids = sorted(patients)
        rng.shuffle(ids)
        total = sum(len(patients[i]) for i in ids)
        taken = 0
        for pid in ids:
            side = "queries" if taken < query_share * total else "gallery"
            taken += len(patients[pid]) if side == "queries" else 0
            for row in patients[pid]:
                row["split"] = side

    used = set()
    for row in rows:
        folder = "excluded" if row["split"] == "excluded" else f"{row['split']}/{row['label']}"
        name = row["source"].name
        if f"{folder}/{name}" in used:           # never overwrite: keep the original split in the name
            name = f"{row['source'].parent.parent.name}_{name}"
        row["path"] = f"{folder}/{name}"
        used.add(row["path"])
    return rows


def check(rows):
    sides = defaultdict(set)
    for row in rows:
        if row["split"] != "excluded":
            sides[row["split"]].add((row["label"], row["patient"]))
    patients = {(s, p) for s in sides for _, p in sides[s]}
    overlap = {p for s, p in patients if s == "queries"} & {p for s, p in patients if s == "gallery"}
    if overlap:
        raise AssertionError(f"Пациенти и в двете части: {sorted(overlap)[:5]}")
    hashes = defaultdict(set)
    for row in rows:
        if row["split"] != "excluded":
            hashes[row["sha1"]].add(row["split"])
    if any(len(s) > 1 for s in hashes.values()):
        raise AssertionError("Еднакъв файл и в двете части.")


def summary(rows):
    counts = Counter((r["split"], r["label"]) for r in rows)
    patients = Counter(r["split"] for r in {(r["split"], r["patient"]): r for r in rows}.values())
    lines = []
    for split in ("gallery", "queries", "excluded"):
        labels = {l: c for (s, l), c in counts.items() if s == split}
        if labels:
            total = sum(labels.values())
            detail = ", ".join(f"{l}: {c}" for l, c in sorted(labels.items()))
            lines.append(f"{split:9} {total:5} изображения, {patients[split]:4} пациента ({detail})")
    return "\n".join(lines)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=DATASET_ROOT / "kermany")
    parser.add_argument("--apply", action="store_true", help="move the files (default: only show the plan)")
    args = parser.parse_args()
    target = DATASET_ROOT / "chest_xray"
    if (target / "gallery").exists() or (target / "queries").exists():
        sys.exit(f"{target / 'gallery'} вече съществува; разделянето е направено.")
    if not args.source.is_dir():
        sys.exit(f"Липсва {args.source}")
    rows = plan(args.source)
    check(rows)
    print(summary(rows))
    if not args.apply:
        print("\nНищо не е преместено. Добавете --apply, за да изпълните разделянето.")
        return
    target.mkdir(parents=True, exist_ok=True)
    (target / "collection.json").write_text(json.dumps(COLLECTION, ensure_ascii=False, indent=2), encoding="utf-8")
    with (target / "split.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, ["path", "original", "label", "patient", "split", "sha1", "note"],
                                extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        destination = target / row["path"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(row["source"], destination)
    for folder in sorted(args.source.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    print(f"\nГотово. Оригиналните пътища са в {target / 'split.csv'}.")


if __name__ == "__main__":
    main()
