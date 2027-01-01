"""Table and proxy models for fast sorting and filtering of installed apps."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui

from ..models import AppEntry, SourceKind, ViewMode, format_date, format_size

COL_NAME = 0
COL_SOURCE = 1
COL_VERSION = 2
COL_SIZE = 3
COL_INSTALLED = 4
COL_REASON = 5

HEADERS = ("Application", "Source", "Version", "Size", "Installed", "Origin / Reason")


class AppTableModel(QtCore.QAbstractTableModel):
    def __init__(self, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._apps: list[AppEntry] = []
        self._icon_cache: dict[str, QtGui.QIcon] = {}
        self._fallback_icons: dict[SourceKind, QtGui.QIcon] = {}

    def _default_icon(self, source: SourceKind) -> QtGui.QIcon:
        cached = self._fallback_icons.get(source)
        if cached is not None:
            return cached
        theme_name = {
            SourceKind.RPM: "package-x-generic",
            SourceKind.FLATPAK: "application-x-executable",
            SourceKind.APPIMAGE: "application-x-executable",
            SourceKind.DESKTOP: "applications-other",
        }.get(source, "package-x-generic")
        icon = QtGui.QIcon.fromTheme(theme_name)
        if icon.isNull():
            icon = QtGui.QIcon.fromTheme("application-x-executable")
        self._fallback_icons[source] = icon
        return icon

    def icon_for(self, app: AppEntry) -> QtGui.QIcon:
        key = app.icon_name or f"__default__:{app.source.value}"
        cached = self._icon_cache.get(key)
        if cached is not None:
            return cached
        icon = QtGui.QIcon()
        if app.icon_name:
            if app.icon_name.startswith("/") and Path(app.icon_name).is_file():
                icon = QtGui.QIcon(app.icon_name)
            else:
                icon = QtGui.QIcon.fromTheme(app.icon_name)
        if icon.isNull():
            icon = self._default_icon(app.source)
        self._icon_cache[key] = icon
        return icon

    def set_apps(self, apps: list[AppEntry]) -> None:
        self.beginResetModel()
        self._apps = list(apps)
        self.endResetModel()

    def app_at(self, row: int) -> AppEntry | None:
        if 0 <= row < len(self._apps):
            return self._apps[row]
        return None

    def all_apps(self) -> list[AppEntry]:
        return list(self._apps)

    def rowCount(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._apps)

    def columnCount(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(HEADERS)

    def headerData(
        self,
        section: int,
        orientation: QtCore.Qt.Orientation,
        role: int = QtCore.Qt.ItemDataRole.DisplayRole,
    ):
        if orientation == QtCore.Qt.Orientation.Horizontal and role == QtCore.Qt.ItemDataRole.DisplayRole:
            if 0 <= section < len(HEADERS):
                return HEADERS[section]
        if orientation == QtCore.Qt.Orientation.Horizontal and role == QtCore.Qt.ItemDataRole.TextAlignmentRole:
            if section == COL_SIZE:
                return int(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
            return int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        return None

    def data(
        self,
        index: QtCore.QModelIndex,
        role: int = QtCore.Qt.ItemDataRole.DisplayRole,
    ):
        if not index.isValid():
            return None
        row = index.row()
        if row < 0 or row >= len(self._apps):
            return None
        app = self._apps[row]
        col = index.column()

        if role == QtCore.Qt.ItemDataRole.DisplayRole:
            if col == COL_NAME:
                prefix = "🛡 " if app.is_protected else ""
                return f"{prefix}{app.name}"
            if col == COL_SOURCE:
                return app.source.value
            if col == COL_VERSION:
                return app.version or "—"
            if col == COL_SIZE:
                return format_size(app.size_bytes)
            if col == COL_INSTALLED:
                return format_date(app.install_time)
            if col == COL_REASON:
                if app.origin and app.reason and app.source == SourceKind.RPM:
                    return f"{app.reason} · {app.origin}"
                return app.reason or app.origin or "—"

        if role == QtCore.Qt.ItemDataRole.DecorationRole and col == COL_NAME:
            return self.icon_for(app)

        if role == QtCore.Qt.ItemDataRole.TextAlignmentRole:
            if col == COL_SIZE:
                return int(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
            return int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)

        if role == QtCore.Qt.ItemDataRole.ToolTipRole:
            tip_lines = [app.name]
            if app.uninstall_ref and app.uninstall_ref != app.name:
                tip_lines.append(f"Package: {app.uninstall_ref}")
            if app.summary:
                tip_lines.append(app.summary)
            if app.is_protected:
                tip_lines.append("Protected core Fedora system package")
            return "\n".join(tip_lines)

        if role == QtCore.Qt.ItemDataRole.UserRole:
            if col == COL_NAME:
                return app.name.lower()
            if col == COL_SOURCE:
                return app.source.value.lower()
            if col == COL_VERSION:
                return app.version.lower()
            if col == COL_SIZE:
                return app.size_bytes
            if col == COL_INSTALLED:
                return app.install_time
            if col == COL_REASON:
                return (app.reason or app.origin).lower()

        return None


class AppFilterProxyModel(QtCore.QSortFilterProxyModel):
    def __init__(self, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self._query = ""
        self._view_mode = ViewMode.APPS
        self._source_filter: SourceKind | None = None
        self.setSortRole(QtCore.Qt.ItemDataRole.UserRole)
        self.setDynamicSortFilter(True)

    def set_query(self, query: str) -> None:
        cleaned = query.strip().lower()
        if cleaned != self._query:
            self._query = cleaned
            self.invalidateFilter()

    def set_view_mode(self, mode: ViewMode) -> None:
        if mode != self._view_mode:
            self._view_mode = mode
            self.invalidateFilter()

    def set_source_filter(self, source: SourceKind | None) -> None:
        if source != self._source_filter:
            self._source_filter = source
            self.invalidateFilter()

    def filterAcceptsRow(
        self,
        source_row: int,
        source_parent: QtCore.QModelIndex,
    ) -> bool:
        model = self.sourceModel()
        if not isinstance(model, AppTableModel):
            return True
        app = model.app_at(source_row)
        if app is None:
            return False

        if self._source_filter is not None and app.source != self._source_filter:
            return False

        if not self._query:
            if self._view_mode == ViewMode.APPS and not app.is_user_facing_app:
                return False
            if self._view_mode == ViewMode.USER_INSTALLED and not app.is_user_installed:
                return False
        else:
            # When searching, still respect view mode except allow finding any matching app in current view.
            if self._view_mode == ViewMode.APPS and not app.is_user_facing_app:
                return False
            if self._view_mode == ViewMode.USER_INSTALLED and not app.is_user_installed:
                return False
            if self._query not in app.search_blob:
                return False

        return True

    def lessThan(
        self,
        source_left: QtCore.QModelIndex,
        source_right: QtCore.QModelIndex,
    ) -> bool:
        left_val = source_left.data(QtCore.Qt.ItemDataRole.UserRole)
        right_val = source_right.data(QtCore.Qt.ItemDataRole.UserRole)
        if isinstance(left_val, int) and isinstance(right_val, int):
            return left_val < right_val
        return str(left_val or "") < str(right_val or "")

    def visible_apps(self) -> list[AppEntry]:
        model = self.sourceModel()
        if not isinstance(model, AppTableModel):
            return []
        result: list[AppEntry] = []
        for row in range(self.rowCount()):
            src = self.mapToSource(self.index(row, 0))
            app = model.app_at(src.row())
            if app is not None:
                result.append(app)
        return result
