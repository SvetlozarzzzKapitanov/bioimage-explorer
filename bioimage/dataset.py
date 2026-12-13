"""Image discovery: <root>/<LABEL>/<image>. Paths are stored relative to the root."""
from dataclasses import dataclass
from pathlib import Path

from .config import SUPPORTED


@dataclass(frozen=True)
class Record:
    path: str          # relative to the dataset root, with "/" separators
    label: str         # name of the parent folder
    size: int
    modified_ns: int


def discover(root: Path) -> list[Record]:
    root = Path(root).resolve()
    if not root.is_dir():
        return []
    records = []
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() not in SUPPORTED or not path.is_file():
            continue
        relative = path.relative_to(root)
        label = relative.parts[-2] if len(relative.parts) > 1 else "без етикет"
        stat = path.stat()
        records.append(Record(relative.as_posix(), label, stat.st_size, stat.st_mtime_ns))
    return records
