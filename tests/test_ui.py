import time

import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication

from bioimage.ui.application import configure_application
from bioimage.ui.main_window import COMPARE, EMPTY, FREE, MainWindow


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    configure_application(application)
    return application


def wait_until(app, condition, timeout=15):
    end = time.monotonic() + timeout
    while not condition() and time.monotonic() < end:
        app.processEvents()
        time.sleep(.005)
    assert condition(), "Timed out waiting for Qt"


@pytest.fixture
def window(app, collections, tmp_path):
    w = MainWindow(dataset_root=collections, cache_dir=tmp_path / "cache", history_path=tmp_path / "history.json")
    w.show()
    wait_until(app, lambda: w.index is not None and w.worker is None)
    yield w
    w.close()
    wait_until(app, lambda: w.worker is None)


def demo_query(collections):
    return collections / "demo" / "queries" / "stripes" / "q.png"


def test_collections_methods_and_bulgarian_labels(app, window):
    assert [window.collection_box.itemText(i) for i in range(window.collection_box.count())] == ["Демо", "Друга"]
    assert window.current_method() == "hog"
    assert "Ивици: 1" in window.library_status.text()
    assert window.stack.currentIndex() == EMPTY


def test_search_compare_view_captions_and_history(app, window, collections):
    window.set_query(demo_query(collections))
    wait_until(app, lambda: len(window.results) == 2 and window.worker is None)
    assert window.stack.currentIndex() == COMPARE
    assert window.compare.captions[0].text() == "Вход · Ивици"
    assert window.compare.captions[1].text().startswith("#1 · Ивици")
    assert "Съвпадат с етикета на входа: 1/2" in window.summary.text()
    assert window.list.item(0).text().startswith("1. Ивици")
    assert len(window.history.store.entries) == 1
    # linked zoom: zooming one pane zooms the other
    left, right = window.compare.panes
    left.zoom = 3
    left.view_changed.emit(3, .3, .4)
    assert right.zoom == 3 and right.center == QPointF(.3, .4)
    # unchanged inputs do not search again
    window.schedule_search()
    assert not window.search_timer.isActive()


def test_filter_chip_resets_on_new_query(app, window, collections):
    window.set_query(demo_query(collections))
    wait_until(app, lambda: len(window.results) == 2 and window.worker is None)
    window.label_filter.setCurrentIndex(window.label_filter.findData("rings"))
    assert window.filter_chip.isVisible() and "Кръгове" in window.filter_chip.text()
    wait_until(app, lambda: len(window.results) == 1 and window.worker is None)
    assert "Съвпадат" not in window.summary.text()
    window.set_query(collections / "demo" / "gallery" / "rings" / "image.png")
    assert window.label_filter.currentData() is None and not window.filter_chip.isVisible()


def test_history_reopens_without_searching(app, window, collections):
    window.set_query(demo_query(collections))
    wait_until(app, lambda: len(window.results) == 2 and window.worker is None)
    entry = window.history.store.entries[0]
    window.top_n.setValue(1)
    wait_until(app, lambda: len(window.results) == 1 and window.worker is None)
    assert len(window.history.store.entries) == 2
    window.open_history(entry)
    assert len(window.results) == 2 and window.top_n.value() == 10
    app.processEvents()
    time.sleep(.3)
    app.processEvents()
    assert window.worker is None and len(window.history.store.entries) == 2


def test_free_mode_tools_and_brightness(app, window, collections):
    window.set_query(demo_query(collections))
    wait_until(app, lambda: len(window.results) == 2 and window.worker is None)
    window.set_mode(FREE)
    assert window.stack.currentIndex() == FREE and all(t.isVisible() for t in window.free_tools)
    ws = window.workspace
    query, match = ws.query, ws.match
    assert query.sceneBoundingRect().height() == pytest.approx(match.sceneBoundingRect().height())
    assert not query.isSelected() and not match.rotation_handle.isVisible()
    match.setSelected(True)
    assert match.rotation_handle.isVisible()
    ws.rotate(90)
    ws.flip_selected(True)
    window.overlay()
    assert match.opacity() == .5 and window.opacity.value() == 50
    assert match.sceneBoundingRect().center() == query.sceneBoundingRect().center()
    before = match.pixmap().toImage().pixel(2, 2)
    window.brightness.setValue(80)
    assert match.pixmap().toImage().pixel(2, 2) != before
    window.reset_view()
    assert match.rotation() == 0 and match.flip_x == 1 and match.opacity() == 1


def test_random_query_and_drop(app, window, collections):
    window.random_query()
    assert window.query_path.endswith("q.png")
    target = collections / "demo" / "gallery" / "rings" / "image.png"
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(target))])
    event = QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, data,
                       Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    window.dropEvent(event)
    assert window.query_path == str(target)


def test_switching_collection_loads_its_index(app, window):
    window.collection_box.setCurrentIndex(1)
    wait_until(app, lambda: window.index is not None and window.current_key()[0] == "other"
               and window.worker is None)
    assert window.current_method() == "hog"


def test_worker_keeps_event_loop_alive_and_close_waits(app, tmp_path):
    w = MainWindow(auto_index=False, dataset_root=tmp_path, history_path=None)
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(True))
    timer.start(5)
    w.start_job(lambda _: time.sleep(.15), lambda _: None, "Test")
    w.show()
    wait_until(app, lambda: w.worker is None)
    assert len(ticks) >= 2
    w.start_job(lambda _: time.sleep(.1), lambda _: None, "Test close")
    w.close()
    assert w._closing and w.worker
    wait_until(app, lambda: w.worker is None)
    assert not w.isVisible()
    timer.stop()


def test_worker_error_restores_controls(app, tmp_path):
    w = MainWindow(auto_index=False, dataset_root=tmp_path, history_path=None)
    errors = []
    w.job_error = errors.append
    w.start_job(lambda _: 1 / 0, lambda _: None, "Failure")
    wait_until(app, lambda: w.worker is None)
    assert errors and "division" in errors[0]
    assert all(control.isEnabled() for control in w.controls)
    w.close()


def test_floating_sidebar_close_returns_home(app, tmp_path):
    w = MainWindow(auto_index=False, dataset_root=tmp_path, history_path=None)
    w.show()
    app.processEvents()
    w.dock.setFloating(True)
    app.processEvents()
    w.dock.close()
    app.processEvents()
    assert not w.dock.isFloating() and not w.dock.isVisible() and w.sidebar_rail.isVisible()
    w.sidebar_rail.click()
    app.processEvents()
    assert w.dock.isVisible()
    w.close()


def test_corner_drag_rotates_freely(app, window, collections):
    import math
    from PySide6.QtTest import QTest
    window.set_query(demo_query(collections))
    window.set_mode(FREE)
    app.processEvents()
    view = window.workspace
    item = view.query
    item.setSelected(True)
    center = item.mapToScene(item.transformOriginPoint())
    start = item.rotation_handle.scenePos()
    delta = start - center
    angle = math.radians(30)
    end = center + QPointF(delta.x() * math.cos(angle) - delta.y() * math.sin(angle),
                          delta.x() * math.sin(angle) + delta.y() * math.cos(angle))
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=view.mapFromScene(start))
    QTest.mouseMove(view.viewport(), view.mapFromScene(end), delay=20)
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=view.mapFromScene(end))
    assert item.rotation() == pytest.approx(30, abs=1)
    menu = view.create_context_menu()
    next(a for a in menu.actions() if a.text() == "Обърни хоризонтално").trigger()
    assert item.flip_x == -1


def test_query_from_other_collection_switches_collection(app, window, collections):
    window.collection_box.setCurrentIndex(1)
    wait_until(app, lambda: window.current_key()[0] == "other" and window.index is not None and window.worker is None)
    window.set_query(demo_query(collections))
    assert window.current_key()[0] == "demo"
    wait_until(app, lambda: len(window.results) == 2 and window.worker is None)
    assert "Съвпадат с етикета на входа" in window.summary.text()
