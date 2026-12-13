"""Side-by-side comparison: two panes with linked zoom and pan."""
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QHBoxLayout,
                               QLabel, QVBoxLayout, QWidget)

from .display import to_pixmap


class ImagePane(QGraphicsView):
    """Shows one image. zoom = 1 means "fit to the pane"; center is a fraction of the image."""
    view_changed = Signal(float, float, float)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setBackgroundBrush(Qt.GlobalColor.black)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAcceptDrops(False)
        self.viewport().setAcceptDrops(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.item = None
        self.array = None
        self.zoom = 1.0
        self.center = QPointF(.5, .5)
        self._syncing = False
        self.horizontalScrollBar().valueChanged.connect(self._scrolled)
        self.verticalScrollBar().valueChanged.connect(self._scrolled)

    def set_array(self, array, brightness=0, contrast=0):
        self.scene().clear()
        self.item = self.array = None
        if array is not None:
            self.array = array
            self.item = QGraphicsPixmapItem(to_pixmap(array, brightness, contrast))
            self.item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
            self.scene().addItem(self.item)
            self.setSceneRect(self.item.boundingRect())
        self.apply()

    def adjust(self, brightness, contrast):
        if self.item is not None:
            self.item.setPixmap(to_pixmap(self.array, brightness, contrast))

    def fit_scale(self):
        rect = self.item.boundingRect()
        view = self.viewport().size()
        return 0.98 * min(view.width() / rect.width(), view.height() / rect.height())

    def apply(self):
        if self.item is None:
            return
        self._syncing = True
        self.resetTransform()
        scale = self.fit_scale() * self.zoom
        self.scale(scale, scale)
        rect = self.item.boundingRect()
        self.centerOn(rect.left() + self.center.x() * rect.width(), rect.top() + self.center.y() * rect.height())
        self._syncing = False

    def sync(self, zoom, cx, cy):
        self.zoom, self.center = zoom, QPointF(cx, cy)
        self.apply()

    def _current_center(self):
        point = self.mapToScene(self.viewport().rect().center())
        rect = self.item.boundingRect()
        return QPointF((point.x() - rect.left()) / rect.width(), (point.y() - rect.top()) / rect.height())

    def _scrolled(self, *_):
        if self._syncing or self.item is None:
            return
        self.center = self._current_center()
        self.view_changed.emit(self.zoom, self.center.x(), self.center.y())

    def wheelEvent(self, event):
        if self.item is None:
            return
        factor = 1.2 if event.angleDelta().y() > 0 else 1 / 1.2
        zoom = max(1.0, min(20.0, self.zoom * factor))
        if zoom == self.zoom:
            return
        before = self.mapToScene(event.position().toPoint())
        self.zoom = zoom
        self.apply()
        after = self.mapToScene(event.position().toPoint())
        rect = self.item.boundingRect()
        current = self._current_center()
        # keep the point under the cursor in place
        self.center = QPointF(current.x() + (before.x() - after.x()) / rect.width(),
                              current.y() + (before.y() - after.y()) / rect.height())
        self.apply()
        self.view_changed.emit(self.zoom, self.center.x(), self.center.y())
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.reset()
        self.view_changed.emit(self.zoom, self.center.x(), self.center.y())

    def reset(self):
        self.zoom, self.center = 1.0, QPointF(.5, .5)
        self.apply()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.apply()


class CompareView(QWidget):
    def __init__(self):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.panes, self.captions = [], []
        for _ in range(2):
            column = QVBoxLayout()
            column.setSpacing(2)
            caption = QLabel()
            caption.setTextFormat(Qt.TextFormat.PlainText)
            caption.setStyleSheet("font-weight: 600; padding: 2px 4px;")
            pane = ImagePane()
            column.addWidget(caption)
            column.addWidget(pane, 1)
            layout.addLayout(column, 1)
            self.panes.append(pane)
            self.captions.append(caption)
        self.panes[0].view_changed.connect(self.panes[1].sync)
        self.panes[1].view_changed.connect(self.panes[0].sync)

    def set_image(self, index, array, caption, brightness=0, contrast=0):
        pane = self.panes[index]
        other = self.panes[1 - index]
        pane.zoom, pane.center = other.zoom, QPointF(other.center)
        pane.set_array(array, brightness, contrast)
        self.captions[index].setText(caption)

    def adjust(self, brightness, contrast):
        for pane in self.panes:
            pane.adjust(brightness, contrast)

    def reset(self):
        for pane in self.panes:
            pane.reset()
