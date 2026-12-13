from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDockWidget


class ResultsDock(QDockWidget):
    collapse_requested = Signal()

    def closeEvent(self, event):
        # Closing a floating panel returns it home and collapses it.
        event.ignore()
        self.collapse_requested.emit()
