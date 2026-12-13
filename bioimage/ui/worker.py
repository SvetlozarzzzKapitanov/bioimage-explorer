from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)

    def __init__(self, operation, parent=None):
        super().__init__(parent)
        self.operation = operation

    def run(self):
        try:
            result = self.operation(self)
            if not self.isInterruptionRequested():
                self.completed.emit(result)
        except Exception as error:
            self.failed.emit(str(error))
