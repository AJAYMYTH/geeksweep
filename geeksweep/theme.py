"""System-palette-aware Qt6 stylesheet for native KDE Plasma / Fedora feel."""

from __future__ import annotations

from PySide6 import QtGui


def build_stylesheet(palette: QtGui.QPalette) -> str:
    window = palette.color(QtGui.QPalette.ColorRole.Window)
    base = palette.color(QtGui.QPalette.ColorRole.Base)
    alt_base = palette.color(QtGui.QPalette.ColorRole.AlternateBase)
    text = palette.color(QtGui.QPalette.ColorRole.WindowText)
    highlight = palette.color(QtGui.QPalette.ColorRole.Highlight)
    highlight_text = palette.color(QtGui.QPalette.ColorRole.HighlightedText)
    mid = palette.color(QtGui.QPalette.ColorRole.Mid)
    is_dark = window.lightness() < 128

    border = "rgba(255, 255, 255, 0.12)" if is_dark else "rgba(15, 23, 42, 0.12)"
    subtle_bg = "rgba(255, 255, 255, 0.05)" if is_dark else "rgba(15, 23, 42, 0.04)"
    chip_hover = "rgba(255, 255, 255, 0.10)" if is_dark else "rgba(15, 23, 42, 0.08)"
    muted = "#94a3b8" if is_dark else "#475569"
    danger = "#ef4444" if is_dark else "#dc2626"
    danger_hover = "#f87171" if is_dark else "#b91c1c"
    header_bg = base.darker(108).name() if is_dark else alt_base.name()

    return f"""
    QMainWindow, QDialog {{
        background-color: {window.name()};
        color: {text.name()};
    }}
    QFrame#topBar {{
        border-bottom: 1px solid {border};
        background-color: {window.name()};
    }}
    QFrame#detailsPanel {{
        border-top: 1px solid {border};
        background-color: {base.name()};
    }}
    QLabel#appTitle {{
        font-size: 16px;
        font-weight: 700;
    }}
    QLabel#mutedText {{
        color: {muted};
    }}
    QLabel#sectionHeading {{
        font-size: 11px;
        font-weight: 700;
        color: {muted};
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }}
    QLabel#summaryBadge {{
        background-color: {subtle_bg};
        border: 1px solid {border};
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 12px;
        color: {muted};
    }}
    QLineEdit#searchInput {{
        padding: 6px 10px;
        border: 1px solid {border};
        border-radius: 7px;
        background-color: {base.name()};
        selection-background-color: {highlight.name()};
    }}
    QLineEdit#searchInput:focus {{
        border: 1px solid {highlight.name()};
    }}
    QPushButton.filterChip {{
        padding: 5px 12px;
        border-radius: 14px;
        border: 1px solid {border};
        background-color: {subtle_bg};
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton.filterChip:hover {{
        background-color: {chip_hover};
    }}
    QPushButton.filterChip:checked {{
        background-color: {highlight.name()};
        color: {highlight_text.name()};
        border-color: {highlight.name()};
        font-weight: 600;
    }}
    QPushButton#dangerButton {{
        background-color: {danger};
        color: #ffffff;
        border: none;
        border-radius: 6px;
        padding: 6px 14px;
        font-weight: 600;
    }}
    QPushButton#dangerButton:hover {{
        background-color: {danger_hover};
    }}
    QPushButton#dangerButton:disabled {{
        background-color: {mid.name()};
        color: {subtle_bg};
    }}
    QPushButton#secondaryButton {{
        border: 1px solid {border};
        border-radius: 6px;
        padding: 6px 12px;
        background-color: {subtle_bg};
    }}
    QPushButton#secondaryButton:hover {{
        background-color: {chip_hover};
    }}
    QTableView {{
        border: none;
        background-color: {base.name()};
        alternate-background-color: {alt_base.name()};
        selection-background-color: {highlight.name()};
        selection-color: {highlight_text.name()};
        gridline-color: transparent;
        outline: 0;
    }}
    QTableView::item {{
        padding: 5px 8px;
        border: none;
    }}
    QHeaderView::section {{
        background-color: {header_bg};
        color: {muted};
        padding: 7px 8px;
        border: none;
        border-bottom: 1px solid {border};
        font-size: 11px;
        font-weight: 700;
        text-transform: uppercase;
        text-align: left;
    }}
    QPlainTextEdit#logOutput {{
        font-family: ui-monospace, "JetBrains Mono", "Hack", monospace;
        font-size: 12px;
        background-color: {base.name()};
        border: 1px solid {border};
        border-radius: 6px;
        padding: 6px;
    }}
    QStatusBar {{
        border-top: 1px solid {border};
        color: {muted};
        font-size: 12px;
    }}
    """
