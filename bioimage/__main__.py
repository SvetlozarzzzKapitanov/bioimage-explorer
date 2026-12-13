"""Entry point: python -m bioimage"""
import sys
import traceback
from datetime import datetime

from .config import PROJECT_ROOT

LOG = PROJECT_ROOT / "bioimage-error.log"

# On Windows, PyTorch must be loaded before Qt: if PySide6 loads first, torch's DLLs
# can fail to initialize (WinError 1114) and the CNN methods break.
try:
    import torch  # noqa: F401
except Exception:                      # CNN methods disappear from the UI; HOG still works
    try:
        with LOG.open("a", encoding="utf-8") as _stream:
            _stream.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S}\nPyTorch не се зарежда; "
                          f"остава само HOG.\n{traceback.format_exc()}")
    except OSError:
        pass


def log_exception(kind, value, tb):
    text = "".join(traceback.format_exception(kind, value, tb))
    try:
        with LOG.open("a", encoding="utf-8") as stream:
            stream.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{text}")
    except OSError:
        pass
    if sys.__stderr__:                  # None in the windowed .exe
        sys.__stderr__.write(text)
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        if QApplication.instance():
            QMessageBox.critical(None, "BioImage Explorer", f"Неочаквана грешка:\n{value}\n\nПодробности: {LOG}")
    except Exception:
        pass


def main():
    sys.excepthook = log_exception      # also catches errors raised inside Qt slots
    from PySide6.QtWidgets import QApplication
    from .ui.application import configure_application
    from .ui.main_window import MainWindow
    from .features import cnn
    if not cnn.torch_available():
        try:
            with LOG.open("a", encoding="utf-8") as stream:
                stream.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S}\n"
                             f"Невронните мрежи не са налични, остава само HOG: {cnn.TORCH_ERROR}\n")
        except OSError:
            pass
    app = QApplication(sys.argv)
    configure_application(app)
    window = MainWindow()
    window.show()
    return app.exec()


def run():
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException:
        log_exception(*sys.exc_info())
        sys.exit(1)


if __name__ == "__main__":
    run()
