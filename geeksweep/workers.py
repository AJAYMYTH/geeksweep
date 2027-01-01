"""Background QThread workers so scanning and uninstalling never freeze the UI."""

from __future__ import annotations

from PySide6 import QtCore

from .actions import build_removal_preview, execute_orphan_cleanup, execute_uninstall
from .leftovers import remove_leftover_path, scan_leftovers
from .models import AppEntry, LeftoverItem, OrphanItem, RemovalPreview
from .scanners import scan_all_applications, scan_orphans


class ScanAppsWorker(QtCore.QThread):
    finished_apps = QtCore.Signal(list)
    failed = QtCore.Signal(str)

    def run(self) -> None:
        try:
            apps = scan_all_applications()
        except Exception as exc:
            self.failed.emit(str(exc))
            return
        self.finished_apps.emit(apps)


class PreviewRemovalWorker(QtCore.QThread):
    finished_preview = QtCore.Signal(object)

    def __init__(self, app: AppEntry, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._app = app

    def run(self) -> None:
        preview: RemovalPreview = build_removal_preview(self._app)
        self.finished_preview.emit(preview)


class UninstallWorker(QtCore.QThread):
    log_line = QtCore.Signal(str)
    finished_uninstall = QtCore.Signal(bool, str)

    def __init__(self, app: AppEntry, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._app = app

    def run(self) -> None:
        ok, msg = execute_uninstall(self._app, self.log_line.emit)
        self.finished_uninstall.emit(ok, msg)


class LeftoverScanWorker(QtCore.QThread):
    finished_leftovers = QtCore.Signal(list)

    def __init__(self, app: AppEntry, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._app = app

    def run(self) -> None:
        items: list[LeftoverItem] = scan_leftovers(self._app)
        self.finished_leftovers.emit(items)


class LeftoverCleanWorker(QtCore.QThread):
    log_line = QtCore.Signal(str)
    finished_clean = QtCore.Signal(int, int)

    def __init__(
        self,
        paths: list[str],
        *,
        permanent: bool = False,
        parent: QtCore.QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._paths = paths
        self._permanent = permanent

    def run(self) -> None:
        ok_count = 0
        fail_count = 0
        for p in self._paths:
            ok, msg = remove_leftover_path(p, permanent=self._permanent)
            self.log_line.emit(msg)
            if ok:
                ok_count += 1
            else:
                fail_count += 1
        self.finished_clean.emit(ok_count, fail_count)


class ScanOrphansWorker(QtCore.QThread):
    finished_orphans = QtCore.Signal(list)

    def run(self) -> None:
        items = scan_orphans()
        self.finished_orphans.emit(items)


class CleanOrphansWorker(QtCore.QThread):
    log_line = QtCore.Signal(str)
    finished_clean = QtCore.Signal(bool, str)

    def __init__(self, items: list[OrphanItem], parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._items = items

    def run(self) -> None:
        ok, msg = execute_orphan_cleanup(self._items, self.log_line.emit)
        self.finished_clean.emit(ok, msg)
