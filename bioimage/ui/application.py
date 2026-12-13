"""Shared application setup, including fonts for Windows offscreen previews."""
import os
import sys
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase


def configure_application(app):
    app.setApplicationName("BioImage Explorer")
    if sys.platform == "win32":
        # The offscreen Qt backend may not enumerate Windows system fonts.
        if not QFontDatabase.families():
            font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/segoeui.ttf"
            QFontDatabase.addApplicationFont(str(font))
        app.setFont(QFont("Segoe UI", 10))
