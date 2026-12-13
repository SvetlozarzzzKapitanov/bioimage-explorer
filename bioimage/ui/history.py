"""Search history: every finished search is kept (with its results) and can be reopened."""
from datetime import datetime
from pathlib import Path
import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDockWidget, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout, QWidget)

LIMIT = 50


class HistoryStore:
    def __init__(self, path):
        self.path = Path(path) if path else None
        self.entries = []
        if self.path and self.path.exists():
            try:
                self.entries = json.loads(self.path.read_text(encoding="utf-8"))[:LIMIT]
            except (OSError, ValueError):
                self.entries = []

    def add(self, entry):
        entry = {"time": datetime.now().isoformat(timespec="seconds"), **entry}
        self.entries.insert(0, entry)
        del self.entries[LIMIT:]
        self.save()
        return entry

    def clear(self):
        self.entries = []
        self.save()

    def save(self):
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.entries, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass


def describe(entry):
    time = entry["time"][11:16]
    date = entry["time"][:10]
    if date != datetime.now().date().isoformat():
        time = f"{date[8:10]}.{date[5:7]} {time}"
    details = [entry.get("collection_title", ""), entry.get("method_title", ""), f"{len(entry['results'])} рез."]
    if entry.get("label_title"):
        details.append(f"само {entry['label_title']}")
    return f"{time}  {Path(entry['query']).name}\n" + " · ".join(d for d in details if d)


class HistoryDock(QDockWidget):
    open_requested = Signal(dict)

    def __init__(self, store, parent=None):
        super().__init__("История на търсенията", parent)
        self.setObjectName("history")
        self.store = store
        panel = QWidget()
        layout = QVBoxLayout(panel)
        hint = QLabel("Двоен клик отваря търсенето с неговите резултати.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.list = QListWidget()
        self.list.setSpacing(3)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemActivated.connect(lambda item: self.open_requested.emit(item.data(Qt.ItemDataRole.UserRole)))
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addStretch()
        clear = QPushButton("Изчисти историята")
        clear.clicked.connect(self.clear)
        row.addWidget(clear)
        layout.addLayout(row)
        self.setWidget(panel)
        self.setMinimumWidth(260)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for entry in self.store.entries:
            item = QListWidgetItem(describe(entry))
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setToolTip(entry["query"])
            self.list.addItem(item)

    def add(self, entry):
        entry = self.store.add(entry)
        self.refresh()
        return entry

    def clear(self):
        self.store.clear()
        self.refresh()
