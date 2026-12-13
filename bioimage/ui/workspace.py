"""Free workspace: move, rotate, flip, scale and overlay the two images by hand."""
import html
import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QTransform
from PySide6.QtWidgets import (QGraphicsEllipseItem, QGraphicsItem, QGraphicsPixmapItem,
                               QGraphicsScene, QGraphicsTextItem, QGraphicsView, QMenu)

from .display import to_pixmap

HEIGHT = 600          # both images start at this scene height, side by side
GAP = 40


class RotationHandle(QGraphicsEllipseItem):
    def __init__(self, image):
        super().__init__(-7, -7, 14, 14, image)
        self.setPos(image.boundingRect().topRight())
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.setBrush(QColor("#48b9ed"))
        self.setPen(QPen(QColor("white"), 1))
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setToolTip("Плъзнете за свободно завъртане")
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setVisible(False)

    def mousePressEvent(self, event):
        image = self.parentItem()
        self.center = image.mapToScene(image.transformOriginPoint())
        self.start_angle = self.angle(event.scenePos())
        self.start_rotation = image.rotation()
        event.accept()

    def angle(self, point):
        return math.degrees(math.atan2(point.y() - self.center.y(), point.x() - self.center.x()))

    def mouseMoveEvent(self, event):
        delta = (self.angle(event.scenePos()) - self.start_angle + 180) % 360 - 180
        image = self.parentItem()
        image.setRotation(self.start_rotation + delta)
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()


class ImageItem(QGraphicsPixmapItem):
    """Display copy of an image; transformations never touch the file or the retrieval."""
    def __init__(self, path, array, caption="", brightness=0, contrast=0, caption_below=False):
        super().__init__(to_pixmap(array, brightness, contrast))
        self.array = array
        self.base_scale = HEIGHT / self.boundingRect().height()
        self.setTransformOriginPoint(self.boundingRect().center())
        self.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
                      QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setToolTip(str(path))
        self.flip_x = self.flip_y = 1
        self.rotation_handle = RotationHandle(self)
        self.caption = QGraphicsTextItem(self)
        self.caption.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.caption.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresParentOpacity)
        self.caption.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.caption_below = caption_below      # so the two captions never overlap when overlaid
        self.set_caption(caption)

    def set_caption(self, text):
        self.caption.setHtml(f'<span style="background-color: rgba(0,0,0,170); color: white;">'
                             f'&nbsp;{html.escape(text)}&nbsp;</span>' if text else "")
        rect = self.boundingRect()
        self.caption.setPos(rect.bottomLeft() if self.caption_below else rect.topLeft())

    def adjust(self, brightness, contrast):
        self.setPixmap(to_pixmap(self.array, brightness, contrast))

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged and hasattr(self, "rotation_handle"):
            self.rotation_handle.setVisible(bool(value))
        return super().itemChange(change, value)

    def flip(self, horizontal=True):
        if horizontal:
            self.flip_x *= -1
        else:
            self.flip_y *= -1
        center = self.boundingRect().center()
        transform = QTransform().translate(center.x(), center.y())
        transform.scale(self.flip_x, self.flip_y)
        transform.translate(-center.x(), -center.y())
        self.setTransform(transform)

    def relative_scale(self):
        return self.scale() / self.base_scale


class Workspace(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setBackgroundBrush(Qt.GlobalColor.black)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setAcceptDrops(False)
        self.viewport().setAcceptDrops(False)
        self.query = self.match = None

    def set_image(self, role, path, array, caption="", brightness=0, contrast=0):
        item = ImageItem(path, array, caption, brightness, contrast, caption_below=role == "match")
        previous = getattr(self, role)
        if previous:
            self.scene().removeItem(previous)
        setattr(self, role, item)
        self.scene().addItem(item)
        self.reset_layout()

    def clear_match(self):
        if self.match:
            self.scene().removeItem(self.match)
            self.match = None
        self.fit()

    def items_(self):
        return [item for item in (self.query, self.match) if item]

    def reset_layout(self):
        """Same height, side by side, nothing selected."""
        self.scene().clearSelection()
        x = 0.0
        for z, item in enumerate((self.query, self.match)):
            if item:
                item.setTransform(QTransform())
                item.flip_x = item.flip_y = 1
                item.setRotation(0)
                item.setScale(item.base_scale)
                item.setOpacity(1)
                item.setZValue(z)
                rect = item.boundingRect()
                # transform origin is the center, so place by the scaled bounding box
                item.setPos(0, 0)
                left = item.mapToScene(rect.topLeft()).x()
                top = item.mapToScene(rect.topLeft()).y()
                item.setPos(x - left, -top)
                x += rect.width() * item.base_scale + GAP
        self.fit()

    def adjust(self, brightness, contrast):
        for item in self.items_():
            item.adjust(brightness, contrast)

    def selected(self):
        return [item for item in self.scene().selectedItems() if isinstance(item, ImageItem)]

    def fit(self):
        rect = self.scene().itemsBoundingRect().adjusted(-20, -20, 20, 20)
        self.setSceneRect(rect)
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)

    def rotate(self, angle):
        for item in self.selected():
            item.setRotation(item.rotation() + angle)

    def scale_selected(self, factor):
        for item in self.selected():
            item.setScale(item.base_scale * max(.1, min(10, item.relative_scale() * factor)))

    def flip_selected(self, horizontal):
        for item in self.selected():
            item.flip(horizontal)

    def set_match_opacity(self, value):
        if self.match:
            self.match.setOpacity(value / 100)

    def overlay(self):
        """Put the result exactly over the input image (same center, same height)."""
        if self.query and self.match:
            self.match.setScale(self.match.base_scale * self.query.relative_scale())
            self.match.setRotation(0)
            offset = self.query.mapToScene(self.query.boundingRect().center()) - \
                self.match.mapToScene(self.match.boundingRect().center())
            self.match.setPos(self.match.pos() + offset)
            self.match.setOpacity(.5)
            self.match.setZValue(1)
            self.fit()

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        if .02 < self.transform().m11() * factor < 30:
            self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
            self.scale(factor, factor)
        event.accept()

    def contextMenuEvent(self, event):
        item = self.itemAt(event.pos())
        while item is not None and not isinstance(item, ImageItem):
            item = item.parentItem()
        if item is not None and not item.isSelected():
            self.scene().clearSelection()
            item.setSelected(True)
        menu = self.create_context_menu()
        menu.exec(event.globalPos())
        menu.deleteLater()
        event.accept()

    def create_context_menu(self):
        menu = QMenu(self)
        selected = bool(self.selected())
        for text, callback in [
            ("Завърти -90°", lambda: self.rotate(-90)),
            ("Завърти +90°", lambda: self.rotate(90)),
            ("Обърни хоризонтално", lambda: self.flip_selected(True)),
            ("Обърни вертикално", lambda: self.flip_selected(False)),
            ("Увеличи изображението", lambda: self.scale_selected(1.1)),
            ("Намали изображението", lambda: self.scale_selected(1 / 1.1)),
        ]:
            action = menu.addAction(text, callback)
            action.setEnabled(selected)
        menu.addSeparator()
        action = menu.addAction("Наслагване", self.overlay)
        action.setEnabled(self.query is not None and self.match is not None)
        menu.addAction("Начална подредба", self.reset_layout)
        menu.addAction("Побери в изгледа", self.fit)
        return menu
