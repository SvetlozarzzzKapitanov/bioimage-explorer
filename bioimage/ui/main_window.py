from collections import Counter
from pathlib import Path
import random
import time

from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSlider, QSpinBox, QStackedWidget, QToolBar,
    QToolButton, QVBoxLayout, QWidget,
)

from ..collection import list_collections
from ..config import CACHE_DIR, DATASET_ROOT, HISTORY_PATH, SUPPORTED
from ..dataset import Record, discover
from ..features import get_extractor
from ..index import Match
from ..library import refresh_library
from .compare_view import CompareView
from .display import load_display
from .history import HistoryDock, HistoryStore
from .sidebar import ResultsDock
from .worker import Worker
from .workspace import Workspace

COMPARE, FREE, EMPTY = 0, 1, 2


def slider(minimum, maximum, value, width=110):
    widget = QSlider(Qt.Orientation.Horizontal)
    widget.setRange(minimum, maximum)
    widget.setValue(value)
    widget.setFixedWidth(width)
    return widget


class MainWindow(QMainWindow):
    def __init__(self, auto_index=True, dataset_root=DATASET_ROOT, cache_dir=CACHE_DIR,
                 history_path=HISTORY_PATH, collection=None, method=None):
        super().__init__()
        self.setWindowTitle("BioImage Explorer")
        self.resize(1400, 860)
        self.setAcceptDrops(True)
        self.cache_dir = Path(cache_dir)
        self.collections = {c.id: c for c in list_collections(dataset_root)}
        self.indexes = {}                    # (collection id, method) -> ImageIndex
        self.index = self.query_path = self.worker = None
        self.results, self.controls, self.shown_context = [], [], None
        self.display_cache = {}
        self._on_success = None
        self._closing = self._search_pending = self._updating = False
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(250)
        self.search_timer.timeout.connect(self.search)

        self.build_toolbar()
        self.compare = CompareView()
        self.workspace = Workspace()
        self.empty = QLabel("Изберете входно изображение или го пуснете тук с мишката.\n\n"
                            "„Случайно изображение“ взема снимка, която не е в базата за търсене.")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setStyleSheet("color: #9a9a9a; font-size: 15px; border: 2px dashed #555; border-radius: 8px;")
        self.stack = QStackedWidget()
        for page in (self.compare, self.workspace, self.empty):
            self.stack.addWidget(page)
        self.stack.setCurrentIndex(EMPTY)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(6, 4, 6, 4)
        canvas = QHBoxLayout()
        canvas.addWidget(self.stack, 1)
        self.sidebar_rail = QToolButton()
        self.sidebar_rail.setText("‹")
        self.sidebar_rail.setToolTip("Покажи панела с резултати")
        self.sidebar_rail.setFixedWidth(28)
        self.sidebar_rail.clicked.connect(self.show_sidebar)
        self.sidebar_rail.hide()
        canvas.addWidget(self.sidebar_rail)
        layout.addLayout(canvas, 1)
        notice = QLabel("Сходството е визуално (косинусово сходство на признаците) — не е диагноза или вероятност.")
        notice.setStyleSheet("color: #9a9a9a;")
        layout.addWidget(notice)
        self.setCentralWidget(central)

        self.build_sidebar(collection, method)
        self.history = HistoryDock(HistoryStore(history_path), self)
        self.history.open_requested.connect(self.open_history)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.history)
        self.history.hide()
        self.history.visibilityChanged.connect(self.history_button.setChecked)
        view = self.menuBar().addMenu("Изглед")
        view.addAction("Панел с резултати", self.toggle_sidebar)
        view.addAction("История на търсенията", self.toggle_history)

        self.progress = QProgressBar()
        self.progress.setMaximumWidth(220)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().showMessage("Готово" if self.collections else f"Няма колекции в {dataset_root}")
        self.set_mode(COMPARE)
        if auto_index and self.collections:
            QTimer.singleShot(0, self.ensure_index)

    # ---------- layout ----------
    def build_toolbar(self):
        bar = QToolBar("Инструменти")
        bar.setMovable(False)
        self.addToolBar(bar)
        choose = QPushButton("Избери изображение…")
        choose.clicked.connect(self.choose_query)
        bar.addWidget(choose)
        self.random_button = QPushButton("Случайно изображение")
        self.random_button.setToolTip("Изображение от заявките на колекцията — не е в базата за търсене.")
        self.random_button.clicked.connect(self.random_query)
        bar.addWidget(self.random_button)
        self.controls += [choose, self.random_button]
        bar.addSeparator()
        group = QActionGroup(self)
        self.mode_actions = []
        for mode, text, tip in [(COMPARE, "Една до друга", "Двете изображения с общо увеличение и преместване"),
                                (FREE, "Свободно", "Местене, завъртане, обръщане и наслагване")]:
            action = QAction(text, self)
            action.setCheckable(True)
            action.setToolTip(tip)
            action.triggered.connect(lambda _=False, m=mode: self.set_mode(m))
            group.addAction(action)
            bar.addAction(action)
            self.mode_actions.append(action)
        bar.addSeparator()
        bar.addWidget(QLabel(" Яркост "))
        self.brightness = slider(-100, 100, 0)
        bar.addWidget(self.brightness)
        bar.addWidget(QLabel(" Контраст "))
        self.contrast = slider(-100, 100, 0)
        bar.addWidget(self.contrast)
        for widget in (self.brightness, self.contrast):
            widget.valueChanged.connect(self.adjust_images)
        bar.addAction("Нулирай", self.reset_adjustments).setToolTip("Върни яркостта и контраста")
        bar.addSeparator()
        self.opacity_label = QLabel(" Прозрачност на резултата ")
        self.opacity = slider(10, 100, 100)
        self.opacity.valueChanged.connect(lambda v: self.workspace.set_match_opacity(v))
        self.overlay_action = QAction("Наслагване", self)
        self.overlay_action.setToolTip("Сложи резултата върху входното изображение")
        self.overlay_action.triggered.connect(self.overlay)
        self.free_tools = [bar.addWidget(self.opacity_label), bar.addWidget(self.opacity)]
        bar.addAction(self.overlay_action)
        self.free_tools.append(self.overlay_action)
        bar.addSeparator()
        bar.addAction("Побери", self.fit_view).setToolTip("Побери изображенията в изгледа")
        bar.addAction("Начален изглед", self.reset_view).setToolTip("Без увеличение и трансформации")
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(spacer)
        self.history_button = QAction("История", self)
        self.history_button.setCheckable(True)
        self.history_button.setToolTip("Предишни търсения")
        self.history_button.triggered.connect(lambda checked: self.history.setVisible(checked))
        bar.addAction(self.history_button)

    def build_sidebar(self, collection, method):
        self.dock = ResultsDock("Търсене и резултати", self)
        self.dock.setObjectName("results")
        self.dock.setMinimumWidth(310)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.collapse_requested.connect(self.collapse_sidebar)
        self.dock.visibilityChanged.connect(lambda visible: self.sidebar_rail.setVisible(not visible))
        panel = QWidget()
        side = QVBoxLayout(panel)
        side.addWidget(QLabel("Колекция:"))
        self.collection_box = QComboBox()
        for c in self.collections.values():
            self.collection_box.addItem(c.title, c.id)
        if collection in self.collections:
            self.collection_box.setCurrentIndex(self.collection_box.findData(collection))
        self.collection_box.currentIndexChanged.connect(self.collection_changed)
        side.addWidget(self.collection_box)
        side.addWidget(QLabel("Метод за извличане на признаци:"))
        self.method = QComboBox()
        self.method.currentIndexChanged.connect(self.method_changed)
        side.addWidget(self.method)
        self.library_status = QLabel()
        self.library_status.setWordWrap(True)
        self.library_status.setTextFormat(Qt.TextFormat.PlainText)
        side.addWidget(self.library_status)
        refresh = QPushButton("Обнови базата")
        refresh.setToolTip("Обработват се само новите и променените изображения.")
        refresh.clicked.connect(self.build_index)
        side.addWidget(refresh)
        row = QHBoxLayout()
        row.addWidget(QLabel("Брой резултати:"))
        self.top_n = QSpinBox()
        self.top_n.setRange(1, 100)
        self.top_n.setValue(10)
        self.top_n.valueChanged.connect(self.schedule_search)
        row.addWidget(self.top_n)
        row.addStretch()
        side.addLayout(row)
        side.addWidget(QLabel("Покажи само етикет:"))
        self.label_filter = QComboBox()
        self.label_filter.currentIndexChanged.connect(self.filter_changed)
        side.addWidget(self.label_filter)
        self.filter_chip = QPushButton()
        self.filter_chip.setStyleSheet("background: #8a5a00; color: white; border-radius: 10px; padding: 3px 10px;")
        self.filter_chip.setToolTip("Премахни филтъра")
        self.filter_chip.clicked.connect(lambda: self.label_filter.setCurrentIndex(0))
        self.filter_chip.hide()
        side.addWidget(self.filter_chip, 0, Qt.AlignmentFlag.AlignLeft)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        side.addWidget(self.summary)
        self.list = QListWidget()
        self.list.setSpacing(3)
        self.list.currentItemChanged.connect(self.select_result)
        side.addWidget(self.list, 1)
        self.dock.setWidget(panel)
        self.controls += [self.collection_box, self.method, refresh, self.top_n, self.label_filter]
        self.collection_changed(method=method)

    # ---------- panels ----------
    def collapse_sidebar(self):
        self.dock.setFloating(False)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.hide()
        self.sidebar_rail.show()

    def show_sidebar(self):
        self.dock.show()
        self.dock.raise_()
        self.sidebar_rail.hide()

    def toggle_sidebar(self):
        self.collapse_sidebar() if self.dock.isVisible() else self.show_sidebar()

    def toggle_history(self):
        self.history.setVisible(not self.history.isVisible())

    # ---------- view tools ----------
    def set_mode(self, mode):
        self.mode = mode
        self.mode_actions[mode].setChecked(True)
        for tool in self.free_tools:
            tool.setVisible(mode == FREE)
        self.stack.setCurrentIndex(mode if self.query_path else EMPTY)
        if mode == FREE:
            QTimer.singleShot(0, self.workspace.fit)

    def adjustments(self):
        return self.brightness.value(), self.contrast.value()

    def adjust_images(self, *_):
        self.compare.adjust(*self.adjustments())
        self.workspace.adjust(*self.adjustments())

    def reset_adjustments(self):
        self.brightness.setValue(0)
        self.contrast.setValue(0)

    def overlay(self):
        self.workspace.overlay()
        self.opacity.setValue(50)

    def fit_view(self):
        self.compare.reset() if self.mode == COMPARE else self.workspace.fit()

    def reset_view(self):
        self.compare.reset()
        self.workspace.reset_layout()
        self.opacity.setValue(100)

    def display_array(self, path):
        path = str(path)
        if path not in self.display_cache:
            if len(self.display_cache) > 30:
                self.display_cache.pop(next(iter(self.display_cache)))
            self.display_cache[path] = load_display(path)
        return self.display_cache[path]

    def show_image(self, role, path, caption):
        array = self.display_array(path)
        index = 0 if role == "query" else 1
        self.compare.set_image(index, array, caption, *self.adjustments())
        self.workspace.set_image(role, path, array, caption, *self.adjustments())
        if role == "match":
            self.workspace.set_match_opacity(self.opacity.value())

    def clear_match(self):
        self.compare.set_image(1, None, "")
        self.workspace.clear_match()

    # ---------- background jobs ----------
    def start_job(self, operation, success, message):
        if self.worker:
            return
        self._on_success = success
        for control in self.controls:
            control.setEnabled(False)
        self.progress.setRange(0, 0)
        self.progress.show()
        self.statusBar().showMessage(message)
        self.worker = Worker(operation, self)
        self.worker.progress.connect(self.update_progress)
        self.worker.completed.connect(self.job_result)
        self.worker.failed.connect(self.job_error)
        self.worker.finished.connect(self.job_finished)
        self.worker.start()

    @Slot(int, int)
    def update_progress(self, current, total):
        self.progress.setRange(0, total)
        self.progress.setValue(current)

    @Slot(object)
    def job_result(self, value):
        if not self._closing:
            try:
                self._on_success(value)
            except Exception as error:
                self.job_error(str(error))

    @Slot(str)
    def job_error(self, message):
        if not self._closing:
            QMessageBox.warning(self, "Операцията не завърши", message)
            self.statusBar().showMessage("Грешка: " + message)

    @Slot()
    def job_finished(self):
        self.progress.hide()
        for control in self.controls:
            control.setEnabled(True)
        self.worker.deleteLater()
        self.worker = None
        self._on_success = None
        if self._closing:
            self.close()
        elif self.index is None and self.current_key():
            self.ensure_index()              # the collection or method changed during the job
        elif self._search_pending:
            self._search_pending = False
            self.search_timer.start()

    # ---------- collection, method, index ----------
    def current_collection(self):
        return self.collections.get(self.collection_box.currentData())

    def current_method(self):
        return self.method.currentData()

    def current_key(self):
        collection = self.current_collection()
        return (collection.id, self.current_method()) if collection else None

    def collection_changed(self, *_, method=None):
        collection = self.current_collection()
        self._updating = True
        self.method.clear()
        if collection:
            for name in collection.usable_methods():
                self.method.addItem(get_extractor(name).title, name)
            wanted = method if method in collection.usable_methods() else collection.preferred_method()
            self.method.setCurrentIndex(max(0, self.method.findData(wanted)))
        self._updating = False
        self.index = None
        self.results = []
        self.render_results()
        if self.worker is None and collection and self.isVisible():
            self.ensure_index()

    def method_changed(self, *_):
        if not self._updating:
            self.ensure_index()

    def ensure_index(self):
        key = self.current_key()
        if key is None:
            return
        if key in self.indexes:
            self.use_index(self.indexes[key], key)
        else:
            self.build_index()

    def build_index(self):
        if self.worker or self._closing or self.current_key() is None:
            return
        collection, method = self.current_collection(), self.current_method()
        key, title = self.current_key(), get_extractor(method).title
        self.library_status.setText(f"{title}: обновяване на базата…")
        cache = collection.cache(method, cache_dir=self.cache_dir)
        self.start_job(lambda worker: refresh_library(
            method, collection.gallery, cache, worker.progress.emit, worker.isInterruptionRequested),
            lambda index: self.use_index(index, key), f"{collection.title} · {title}: зареждане на базата…")

    def use_index(self, index, key):
        self.indexes[key] = index
        if key != self.current_key():
            return
        collection = self.current_collection()
        self.index = index
        old_label = self.label_filter.currentData()
        self._updating = True
        self.label_filter.clear()
        self.label_filter.addItem("Всички", None)
        for label in sorted({r.label for r in index.records}):
            self.label_filter.addItem(collection.label_title(label), label)
        self.label_filter.setCurrentIndex(max(0, self.label_filter.findData(old_label)))
        self._updating = False
        self.update_chip()
        counts = Counter(r.label for r in index.records)
        text = f"База: {len(index.records)} изображения (" + ", ".join(
            f"{collection.label_title(l)}: {c}" for l, c in sorted(counts.items())) + ")"
        if index.stats.get("computed"):
            text += f"\nНово обработени: {index.stats['computed']}"
        if not index.records:
            text = f"Базата е празна. Поставете изображения в {collection.gallery}/<етикет>/."
        if index.warnings:
            text += f"\nПропуснати файлове: {len(index.warnings)} (вижте подсказката)"
        self.library_status.setText(text)
        self.library_status.setToolTip("\n".join([str(collection.gallery)] + index.warnings[:30]))
        self.statusBar().showMessage(text.splitlines()[0])
        self.schedule_search()

    # ---------- query ----------
    def choose_query(self):
        collection = self.current_collection()
        start = collection.queries if collection and collection.queries.is_dir() else Path.home()
        path, _ = QFileDialog.getOpenFileName(self, "Входно изображение", str(start),
                                              "Изображения (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)")
        if path:
            self.set_query(path)

    def random_query(self):
        collection = self.current_collection()
        if collection is None:
            return
        root = collection.queries if collection.queries.is_dir() else collection.gallery
        records = discover(root)
        if records:
            self.set_query(root / random.choice(records).path)

    def query_label(self, path):
        """(collection, label) when the image belongs to a known collection."""
        collections = [self.current_collection()] + list(self.collections.values())
        for collection in filter(None, collections):
            label = collection.known_label(path)
            if label:
                return collection, label
        return None, None

    def query_caption(self):
        collection, label = self.query_label(self.query_path)
        return "Вход" + (f" · {collection.label_title(label)}" if label else "")

    def set_query(self, path):
        try:
            self.display_array(path)
        except Exception as error:
            self.job_error(f"Изображението не може да се отвори: {error}")
            return
        self.query_path = str(path)
        self._updating = True
        self.label_filter.setCurrentIndex(0)           # a new input starts without a filter
        self._updating = False
        self.update_chip()
        self.show_image("query", path, self.query_caption())
        self.stack.setCurrentIndex(self.mode)
        self.results = []
        owner = self.owner(path)
        if owner and owner.id != self.collection_box.currentData():
            # an image from another collection is searched in its own collection
            self.collection_box.setCurrentIndex(self.collection_box.findData(owner.id))
            self.statusBar().showMessage(f"Изображението е от колекция „{owner.title}“ — търсенето е в нея.")
        self.render_results()
        self.schedule_search()

    def owner(self, path):
        return next((c for c in self.collections.values() if c.known_label(path)), None)

    def filter_changed(self, *_):
        self.update_chip()
        self.schedule_search()

    def update_chip(self):
        label = self.label_filter.currentData()
        self.filter_chip.setVisible(label is not None)
        self.filter_chip.setText(f"Филтър: {self.label_filter.currentText()}  ✕")

    def context(self):
        return (self.current_key(), self.top_n.value(), self.label_filter.currentData(), self.query_path)

    def schedule_search(self, *_):
        if (not self._updating and self.query_path and self.index is not None and not self._closing
                and self.context() != self.shown_context):
            self.search_timer.start()

    def search(self):
        self.search_timer.stop()
        if self._closing:
            return
        if self.worker:
            self._search_pending = True
            return
        if self.index is None or not self.query_path or self.context() == self.shown_context:
            return
        index, context = self.index, self.context()
        _, top_n, label, query = context

        def run(_):
            start = time.perf_counter()
            results = index.search(query, top_n, label)
            return results, time.perf_counter() - start
        self.start_job(run, lambda value: self.show_results(value, context),
                       f"Търсене ({get_extractor(index.method).title})…")

    def show_results(self, value, context):
        results, seconds = value
        if context != self.context():          # inputs changed while searching
            self.schedule_search()
            return
        self.results, self.shown_context = results, context
        self.render_results()
        collection = self.current_collection()
        method = get_extractor(self.index.method).title
        self.statusBar().showMessage(f"{len(results)} резултата за {1000 * seconds:.0f} ms · {method}")
        label = self.label_filter.currentData()
        self.history.add({
            "collection": collection.id, "collection_title": collection.title,
            "method": self.index.method, "method_title": method, "top_n": self.top_n.value(),
            "label": label, "label_title": collection.label_title(label) if label else None,
            "query": self.query_path,
            "results": [[m.path, m.record.label, m.score] for m in results],
        })

    def open_history(self, entry):
        """Show a past search exactly as it was, without searching again."""
        if entry["collection"] not in self.collections or not Path(entry["query"]).exists():
            self.job_error("Входното изображение или колекцията на това търсене вече не съществуват.")
            return
        if self.worker:
            self.statusBar().showMessage("Изчакайте текущата операция и опитайте отново.")
            return
        self._updating = True
        self.collection_box.setCurrentIndex(self.collection_box.findData(entry["collection"]))
        self._updating = False
        self.collection_changed(method=entry["method"])
        self._updating = True
        self.top_n.setValue(entry["top_n"])
        self.label_filter.clear()
        self.label_filter.addItem("Всички", None)
        if entry.get("label"):
            self.label_filter.addItem(entry.get("label_title") or entry["label"], entry["label"])
            self.label_filter.setCurrentIndex(1)
        self.query_path = entry["query"]
        self._updating = False
        self.update_chip()
        self.show_image("query", self.query_path, self.query_caption())
        self.stack.setCurrentIndex(self.mode)
        self.results = [Match(Record(Path(p).name, label, 0, 0), score, p)
                        for p, label, score in entry["results"] if Path(p).exists()]
        self.shown_context = self.context()
        self.render_results()
        self.statusBar().showMessage(f"Запазено търсене от {entry['time'].replace('T', ' ')} · "
                                     f"{entry.get('method_title', entry['method'])}")

    # ---------- results ----------
    def render_results(self, *_):
        self.list.clear()
        self.clear_match()
        collection = self.current_collection()
        title = collection.label_title if collection else (lambda l: l)
        for rank, match in enumerate(self.results, 1):
            item = QListWidgetItem(f"{rank}. {title(match.record.label)} · {match.score:.4f}\n{Path(match.path).name}")
            item.setData(Qt.ItemDataRole.UserRole, (rank, match))
            item.setToolTip(match.path)
            self.list.addItem(item)
        summary = ""
        if self.results:
            counts = Counter(m.record.label for m in self.results)
            summary = "Етикети в резултатите: " + ", ".join(f"{title(l)}: {c}" for l, c in counts.most_common())
            _, label = self.query_label(self.query_path)
            owner = self.owner(self.query_path)
            if label and owner is collection and self.label_filter.currentData() is None:
                summary += f"\nСъвпадат с етикета на входа: {counts.get(label, 0)}/{len(self.results)}"
            elif owner is not None and owner is not collection:
                summary += f"\nВнимание: входът е от колекция „{owner.title}“."
        self.summary.setText(summary)
        if self.results:
            self.list.setCurrentRow(0)

    def select_result(self, current, previous):
        if not current:
            return
        rank, match = current.data(Qt.ItemDataRole.UserRole)
        collection = self.current_collection()
        label = collection.label_title(match.record.label) if collection else match.record.label
        try:
            self.show_image("match", match.path, f"#{rank} · {label} · сходство {match.score:.3f}")
        except Exception as error:
            self.clear_match()
            self.job_error(str(error))

    # ---------- drag and drop ----------
    def dropped_file(self, event):
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        files = [Path(u.toLocalFile()) for u in urls if u.isLocalFile()]
        return next((f for f in files if f.suffix.lower() in SUPPORTED), None)

    def dragEnterEvent(self, event):
        if self.dropped_file(event):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if self.dropped_file(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = self.dropped_file(event)
        if path:
            event.acceptProposedAction()
            self.set_query(path)

    def closeEvent(self, event):
        self.search_timer.stop()
        if self.worker and self.worker.isRunning():
            self._closing = True
            self.worker.requestInterruption()
            self.statusBar().showMessage("Изчакване на фоновата операция…")
            event.ignore()
        else:
            event.accept()
