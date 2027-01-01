"""Entry point for `python3 -m geeksweep` and the `geeksweep` script."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import __app_name__, __version__
from .theme import build_stylesheet
from .ui.main_window import MainWindow


def _resolve_app_icon() -> QtGui.QIcon:
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "geeksweep.svg")
    candidates.append(Path(__file__).resolve().parent.parent / "assets" / "geeksweep.svg")
    for icon_path in candidates:
        if icon_path.is_file():
            return QtGui.QIcon(str(icon_path))
    return QtGui.QIcon.fromTheme("system-software-install")


def main(argv: list[str] | None = None) -> int:
    # Avoid Wayland/Qt fractional-scale artifacts while respecting native DPI.
    if os.environ.get("QT_QPA_PLATFORM") is None and os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")

    app = QtWidgets.QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("geeksweep")

    icon = _resolve_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    app.setStyleSheet(build_stylesheet(app.palette()))

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
