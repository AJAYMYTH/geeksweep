# Contributing to GeekSweep

Thank you for contributing! GeekSweep aims to stay fast, safe, readable, and dependency-light on Linux desktops.

## Local Development

```bash
python3 -m geeksweep
```

### Requirements
- Python 3.10+
- PySide6 (Qt 6)
- `dnf5`, `rpm`, `flatpak`, `pkexec`, `gio` (`glib2`), `xdg-open` (`xdg-utils`)

## Running Tests

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall -q geeksweep tests
```

## Headless UI Smoke Check

```bash
QT_QPA_PLATFORM=offscreen python3 -c "
from PySide6 import QtWidgets
from geeksweep.theme import build_stylesheet
from geeksweep.ui.main_window import MainWindow
app = QtWidgets.QApplication([])
app.setStyleSheet(build_stylesheet(app.palette()))
win = MainWindow(auto_scan=False)
win.show()
app.processEvents()
win.close()
"
```

## Safety Guidelines for Pull Requests
- Never run the GUI process as root. Use `pkexec` strictly for targeted package manager commands.
- Always validate package/app identifiers with `is_valid_package_ref()` and pass `--` before package names.
- Never use `shell=True` in `subprocess` calls.
- Never delete files outside `$HOME` or follow symlinks in leftover cleanup.
- Default destructive user-file actions to recoverable Trash (`gio trash`).
- Keep unit tests passing and add tests for any new parser, scanner, or safety guard.
