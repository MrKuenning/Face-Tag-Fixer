"""
Entry point for Photo Face Fixer — Picasa & Windows People Tag Editor.
"""

import os
import sys
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication
from main_window import DARK_STYLESHEET, MainWindow


def _resource_path(rel_path: str) -> str:
    """Resolve a resource path from PyInstaller bundle or project root/assets."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = os.path.join(meipass, rel_path)
        if os.path.exists(candidate):
            return candidate
        return os.path.join(meipass, os.path.basename(rel_path))
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(project_root, rel_path)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_STYLESHEET)

    icon_path = _resource_path(os.path.join("assets", "app_icon.ico"))
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    window = MainWindow()
    if os.path.exists(icon_path):
        window.setWindowIcon(QIcon(icon_path))
    window.show()

    # Allow passing file/folder paths on command line
    if len(sys.argv) > 1:
        from metadata_engine import IMAGE_EXTENSIONS

        paths = []
        for arg in sys.argv[1:]:
            if os.path.isdir(arg):
                for root, _, files in os.walk(arg):
                    for f in files:
                        if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS:
                            paths.append(os.path.join(root, f))
            elif os.path.isfile(arg) and os.path.splitext(arg)[1].lower() in IMAGE_EXTENSIONS:
                paths.append(arg)
        if paths:
            window._enqueue_files(paths)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
