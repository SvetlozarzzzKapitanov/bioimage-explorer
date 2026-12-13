"""Brain MRI collection: T1-weighted contrast-enhanced MRI slices with three tumor types.

Source: Jun Cheng, "brain tumor dataset", figshare (doi:10.6084/m9.figshare.1512427),
3064 images (512x512) from 233 patients. Cite: Cheng et al., PLoS ONE 2015; 2016.

    python -m scripts.prepare_brain_mri

Downloads four zip files (~880 MB) into dataset/_downloads/, checks their MD5, reads the
MATLAB files and writes 8-bit PNGs to dataset/brain_mri/{gallery,queries}/<tumor>/, split
80/20 by patient (every patient is on one side only), plus split.csv and collection.json.
"""
import argparse
import csv
import hashlib
import io
import json
import random
import shutil
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

from bioimage.config import DATASET_ROOT

FILES = [  # name, figshare file id, md5
    ("brainTumorDataPublic_1-766.zip", 3381290, "74b949ad33f042e6e103523091cd1428"),
    ("brainTumorDataPublic_767-1532.zip", 3381296, "7e8a875500d2c8a346f270538e29890e"),
    ("brainTumorDataPublic_1533-2298.zip", 3381293, "8227bf6080cb71f15a88be8d25c79ae7"),
    ("brainTumorDataPublic_2299-3064.zip", 3381302, "b378a80d6174e5317d59eb28430c6652"),
]
LABELS = {1: "meningioma", 2: "glioma", 3: "pituitary"}
COLLECTION = {
    "title": "ЯМР на главен мозък — тумори",
    "description": "Т1 ЯМР с контраст, три вида мозъчни тумори (Cheng et al., 2015). "
                   "Галерията и заявките са от различни пациенти.",
    "source": "https://doi.org/10.6084/m9.figshare.1512427",
    "methods": ["hog", "resnet50-imagenet"],
    "default_method": "hog",            # measured: HOG beats ResNet50 here (docs/EVALUATION.md)
    "labels": {"meningioma": "Менингиом", "glioma": "Глиом", "pituitary": "Тумор на хипофизата"},
    "order": 2,
}
QUERY_SHARE = 0.20
SEED = 42


def md5(path):
    digest = hashlib.md5()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(name, file_id, checksum, folder):
    path = folder / name
    if path.exists() and md5(path) == checksum:
        print(f"Използва се {path.name}")
        return path
    folder.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    url = f"https://ndownloader.figshare.com/files/{file_id}"
    request = urllib.request.Request(url, headers={"User-Agent": "BioImage-Explorer"})
    with urllib.request.urlopen(request, timeout=60) as response, open(partial, "wb") as stream:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while block := response.read(1 << 20):
            stream.write(block)
            done += len(block)
            print(f"\r  {name}: {done >> 20}/{total >> 20} MB", end="", flush=True)
    print()
    if md5(partial) != checksum:
        sys.exit(f"Контролната сума на {name} не съвпада; изтеглянето е повредено. Опитайте отново.")
    partial.replace(path)
    return path


def read_mat(data: bytes):
    """MATLAB v7.3 (HDF5) file with struct cjdata: image, label, PID."""
    import h5py
    with h5py.File(io.BytesIO(data), "r") as mat:
        group = mat["cjdata"]
        image = np.array(group["image"]).T            # MATLAB stores column-major
        label = int(np.array(group["label"]).ravel()[0])
        pid = "".join(chr(int(c)) for c in np.array(group["PID"]).ravel() if int(c))
    return image, label, pid.strip()


def to_uint8(image):
    image = image.astype(np.float32)
    low, high = np.percentile(image, (0.5, 99.5))
    return np.uint8(np.clip((image - low) / max(high - low, 1e-6), 0, 1) * 255)


def split(rows, seed=SEED, share=QUERY_SHARE):
    """Stratified by tumor type, grouped by patient."""
    rng = random.Random(seed)
    patients = defaultdict(list)
    for row in rows:
        patients[row["patient"]].append(row)
    by_label = defaultdict(dict)        # a patient is stratified by its most common tumor type
    for pid, own in patients.items():
        by_label[Counter(r["label"] for r in own).most_common(1)[0][0]][pid] = own
    for label, patients in sorted(by_label.items()):
        ids = sorted(patients)
        rng.shuffle(ids)
        total, taken = sum(len(patients[i]) for i in ids), 0
        for pid in ids:
            side = "queries" if taken < share * total else "gallery"
            taken += len(patients[pid]) if side == "queries" else 0
            for row in patients[pid]:
                row["split"] = side
    sides = defaultdict(set)
    for row in rows:
        sides[row["split"]].add(row["patient"])
    if sides["queries"] & sides["gallery"]:
        raise AssertionError("Пациент и в двете части.")
    return rows


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args()
    target = DATASET_ROOT / "brain_mri"
    if (target / "gallery").exists():
        sys.exit(f"{target / 'gallery'} вече съществува.")
    downloads = DATASET_ROOT / "_downloads"
    archives = [download(name, file_id, checksum, downloads) for name, file_id, checksum in FILES]

    staging = target.with_name("brain_mri.partial")
    shutil.rmtree(staging, ignore_errors=True)
    rows, images, seen = [], {}, set()
    for archive in archives:
        with zipfile.ZipFile(archive) as bundle:
            for member in sorted(bundle.namelist(), key=lambda n: (len(n), n)):
                if not member.lower().endswith(".mat"):
                    continue
                image, label, pid = read_mat(bundle.read(member))
                pixels = to_uint8(image)
                digest = hashlib.sha1(pixels.tobytes()).hexdigest()
                if digest in seen:                     # identical slice stored twice
                    continue
                seen.add(digest)
                number = Path(member).stem
                name = f"{LABELS[label]}/{int(number):04d}.png"
                images[name] = pixels
                rows.append({"path": name, "label": LABELS[label], "patient": pid, "original": member})
        print(f"Прочетен {archive.name}: общо {len(rows)} изображения")
    split(rows)
    for row in rows:
        row["path"] = f"{row['split']}/{row['path']}"
        destination = staging / row["path"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(images[row["path"].split("/", 1)[1]]).save(destination)
    with (staging / "split.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, ["path", "original", "label", "patient", "split"])
        writer.writeheader()
        writer.writerows(rows)
    (staging / "collection.json").write_text(json.dumps(COLLECTION, ensure_ascii=False, indent=2), encoding="utf-8")
    staging.rename(target)
    for side in ("gallery", "queries"):
        part = [r for r in rows if r["split"] == side]
        counts = Counter(r["label"] for r in part)
        print(f"{side}: {len(part)} изображения, {len({r['patient'] for r in part})} пациента {dict(counts)}")
    print(f"Готово: {target}")


if __name__ == "__main__":
    main()
