"""Main GeekSweep window — fast sortable table, instant search, and inspector pane."""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from .. import __app_name__, __version__
from ..actions import launch_application, open_path, open_url
from ..exporter import export_csv, export_html, export_json
from ..models import AppEntry, SourceKind, ViewMode, format_date, format_size
from ..workers import ScanAppsWorker
from .orphans_dialog import OrphansDialog
from .table_model import (
    COL_INSTALLED,
    COL_NAME,
    COL_REASON,
    COL_SIZE,
    COL_SOURCE,
    COL_VERSION,
    AppFilterProxyModel,
    AppTableModel,
)
from .uninstall_dialog import UninstallDialog


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, *, auto_scan: bool = True) -> None:
        super().__init__()
        self.setWindowTitle(f"{__app_name__} — Fedora Application Manager")
        self.resize(1180, 740)
        self.setMinimumSize(860, 540)

        self._model = AppTableModel(self)
        self._proxy = AppFilterProxyModel(self)
        self._proxy.setSourceModel(self._model)
        self._scan_worker: ScanAppsWorker | None = None
        self._current_app: AppEntry | None = None

        self._build_ui()
        self._build_shortcuts()
        if auto_scan:
            self.refresh_apps()

    # ------------------------------------------------------------------ UI setup
    def _build_ui(self) -> None:
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        main_layout = QtWidgets.QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Top bar
        top_bar = QtWidgets.QFrame()
        top_bar.setObjectName("topBar")
        top_v = QtWidgets.QVBoxLayout(top_bar)
        top_v.setContentsMargins(16, 12, 16, 12)
        top_v.setSpacing(10)

        row1 = QtWidgets.QHBoxLayout()
        row1.setSpacing(10)
        title_lbl = QtWidgets.QLabel(__app_name__)
        title_lbl.setObjectName("appTitle")
        row1.addWidget(title_lbl)

        self._summary_badge = QtWidgets.QLabel("Scanning…")
        self._summary_badge.setObjectName("summaryBadge")
        row1.addWidget(self._summary_badge)
        row1.addStretch(1)

        self._orphans_btn = QtWidgets.QPushButton("Cleanup Tools")
        self._orphans_btn.setObjectName("secondaryButton")
        self._orphans_btn.clicked.connect(self._open_orphans_dialog)
        row1.addWidget(self._orphans_btn)

        self._export_btn = QtWidgets.QPushButton("Export…")
        self._export_btn.setObjectName("secondaryButton")
        self._export_btn.clicked.connect(self._export_visible)
        row1.addWidget(self._export_btn)

        self._refresh_btn = QtWidgets.QPushButton("Refresh")
        self._refresh_btn.setObjectName("secondaryButton")
        self._refresh_btn.clicked.connect(self.refresh_apps)
        row1.addWidget(self._refresh_btn)

        top_v.addLayout(row1)

        # Search + view + source chips
        row2 = QtWidgets.QHBoxLayout()
        row2.setSpacing(10)

        self._search = QtWidgets.QLineEdit()
        self._search.setObjectName("searchInput")
        self._search.setPlaceholderText("Search applications, package IDs, or descriptions… (Ctrl+F)")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._on_filter_changed)
        row2.addWidget(self._search, 1)

        self._view_combo = QtWidgets.QComboBox()
        self._view_combo.addItem("Applications", ViewMode.APPS)
        self._view_combo.addItem("User-Installed", ViewMode.USER_INSTALLED)
        self._view_combo.addItem("All Packages", ViewMode.ALL)
        self._view_combo.setMinimumWidth(145)
        self._view_combo.currentIndexChanged.connect(self._on_view_mode_changed)
        row2.addWidget(self._view_combo)

        self._source_group = QtWidgets.QButtonGroup(self)
        self._source_group.setExclusive(True)
        source_options: list[tuple[str, SourceKind | None]] = [
            ("All", None),
            ("RPM / DNF", SourceKind.RPM),
            ("Flatpak", SourceKind.FLATPAK),
            ("AppImage", SourceKind.APPIMAGE),
            ("Desktop", SourceKind.DESKTOP),
        ]
        for label, kind in source_options:
            btn = QtWidgets.QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("class", "filterChip")
            if kind is None:
                btn.setChecked(True)
            btn.clicked.connect(lambda _=False, k=kind: self._set_source_filter(k))
            self._source_group.addButton(btn)
            row2.addWidget(btn)

        top_v.addLayout(row2)
        main_layout.addWidget(top_bar)

        # Loading indicator bar
        self._loading_bar = QtWidgets.QProgressBar()
        self._loading_bar.setRange(0, 0)
        self._loading_bar.setFixedHeight(3)
        self._loading_bar.setTextVisible(False)
        main_layout.addWidget(self._loading_bar)

        # Splitter: table + inspector
        splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)

        self._table = QtWidgets.QTableView()
        self._table.setModel(self._proxy)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setSortingEnabled(True)
        self._table.setShowGrid(False)
        self._table.setWordWrap(False)
        self._table.setIconSize(QtCore.QSize(22, 22))
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(34)
        self._table.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._show_context_menu)
        self._table.doubleClicked.connect(self._on_row_double_clicked)
        self._table.selectionModel().currentRowChanged.connect(self._on_selection_changed)

        hdr = self._table.horizontalHeader()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(COL_NAME, QtWidgets.QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(COL_SOURCE, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(COL_VERSION, QtWidgets.QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(COL_SIZE, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(COL_INSTALLED, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(COL_REASON, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self._table.setColumnWidth(COL_VERSION, 145)
        self._table.sortByColumn(COL_NAME, QtCore.Qt.SortOrder.AscendingOrder)

        splitter.addWidget(self._table)
        splitter.addWidget(self._build_details_panel())
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([520, 160])

        main_layout.addWidget(splitter, 1)

        # Status bar
        self._status_bar = self.statusBar()
        self._status_bar.showMessage(f"{__app_name__} {__version__} ready.")

    def _build_details_panel(self) -> QtWidgets.QFrame:
        panel = QtWidgets.QFrame()
        panel.setObjectName("detailsPanel")
        outer = QtWidgets.QHBoxLayout(panel)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(16)

        self._det_icon = QtWidgets.QLabel()
        self._det_icon.setFixedSize(48, 48)
        self._det_icon.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(self._det_icon, 0, QtCore.Qt.AlignmentFlag.AlignTop)

        info_col = QtWidgets.QVBoxLayout()
        info_col.setSpacing(4)

        name_row = QtWidgets.QHBoxLayout()
        self._det_name = QtWidgets.QLabel("Select an application")
        self._det_name.setObjectName("appTitle")
        name_row.addWidget(self._det_name)

        self._det_source_badge = QtWidgets.QLabel("")
        self._det_source_badge.setObjectName("summaryBadge")
        self._det_source_badge.setVisible(False)
        name_row.addWidget(self._det_source_badge)

        self._det_protected_badge = QtWidgets.QLabel("Protected System Package")
        self._det_protected_badge.setStyleSheet(
            "background: rgba(239,68,68,0.16); color: #ef4444; border: 1px solid rgba(239,68,68,0.45); "
            "border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
        )
        self._det_protected_badge.setVisible(False)
        name_row.addWidget(self._det_protected_badge)
        name_row.addStretch(1)
        info_col.addLayout(name_row)

        self._det_summary = QtWidgets.QLabel("Choose an installed app from the table to inspect details, uninstall it safely, or scan for leftover files.")
        self._det_summary.setObjectName("mutedText")
        self._det_summary.setWordWrap(True)
        info_col.addWidget(self._det_summary)

        meta_grid = QtWidgets.QGridLayout()
        meta_grid.setHorizontalSpacing(18)
        meta_grid.setVerticalSpacing(2)
        self._meta_pkg = QtWidgets.QLabel("—")
        self._meta_pkg.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self._meta_ver = QtWidgets.QLabel("—")
        self._meta_size = QtWidgets.QLabel("—")
        self._meta_date = QtWidgets.QLabel("—")
        self._meta_vendor = QtWidgets.QLabel("—")
        self._meta_path = QtWidgets.QLabel("—")
        self._meta_path.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)

        pairs = [
            (0, 0, "Package / ID:", self._meta_pkg),
            (0, 2, "Version:", self._meta_ver),
            (0, 4, "Size:", self._meta_size),
            (1, 0, "Vendor / Origin:", self._meta_vendor),
            (1, 2, "Installed:", self._meta_date),
            (1, 4, "Location:", self._meta_path),
        ]
        for r, c, label, widget in pairs:
            lbl = QtWidgets.QLabel(label)
            lbl.setObjectName("mutedText")
            meta_grid.addWidget(lbl, r, c)
            meta_grid.addWidget(widget, r, c + 1)
        meta_grid.setColumnStretch(5, 1)
        info_col.addLayout(meta_grid)
        outer.addLayout(info_col, 1)

        # Action buttons column
        act_col = QtWidgets.QVBoxLayout()
        act_col.setSpacing(6)

        self._act_uninstall = QtWidgets.QPushButton("Uninstall…")
        self._act_uninstall.setObjectName("dangerButton")
        self._act_uninstall.setMinimumWidth(168)
        self._act_uninstall.setEnabled(False)
        self._act_uninstall.clicked.connect(self._uninstall_selected)
        act_col.addWidget(self._act_uninstall)

        self._act_leftovers = QtWidgets.QPushButton("Scan Leftovers…")
        self._act_leftovers.setObjectName("secondaryButton")
        self._act_leftovers.setMinimumWidth(168)
        self._act_leftovers.setEnabled(False)
        self._act_leftovers.clicked.connect(self._scan_leftovers_selected)
        act_col.addWidget(self._act_leftovers)

        sub_row = QtWidgets.QHBoxLayout()
        sub_row.setSpacing(6)
        self._act_launch = QtWidgets.QPushButton("Launch")
        self._act_launch.setObjectName("secondaryButton")
        self._act_launch.setEnabled(False)
        self._act_launch.clicked.connect(self._launch_selected)
        sub_row.addWidget(self._act_launch)

        self._act_url = QtWidgets.QPushButton("Website")
        self._act_url.setObjectName("secondaryButton")
        self._act_url.setEnabled(False)
        self._act_url.clicked.connect(self._open_selected_url)
        sub_row.addWidget(self._act_url)
        act_col.addLayout(sub_row)

        act_col.addStretch(1)
        outer.addLayout(act_col)

        return panel

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self._scan_worker is not None and self._scan_worker.isRunning():
            self._scan_worker.wait(5000)
        super().closeEvent(event)

    def _build_shortcuts(self) -> None:
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+F"), self, activated=self._search.setFocus)
        QtGui.QShortcut(QtGui.QKeySequence("F5"), self, activated=self.refresh_apps)
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+E"), self, activated=self._export_visible)
        QtGui.QShortcut(QtGui.QKeySequence("Delete"), self._table, activated=self._uninstall_selected)
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+Q"), self, activated=self.close)

    # ------------------------------------------------------------------ Scanning
    def refresh_apps(self) -> None:
        if self._scan_worker is not None and self._scan_worker.isRunning():
            return
        self._refresh_btn.setEnabled(False)
        self._loading_bar.setVisible(True)
        self._status_bar.showMessage("Scanning installed RPM/DNF5, Flatpak, AppImage, and Desktop entries…")

        worker = ScanAppsWorker(self)
        worker.finished_apps.connect(self._on_apps_loaded)
        worker.failed.connect(self._on_scan_failed)
        self._scan_worker = worker
        worker.start()

    def _on_apps_loaded(self, apps: list[AppEntry]) -> None:
        self._loading_bar.setVisible(False)
        self._refresh_btn.setEnabled(True)
        self._model.set_apps(apps)
        self._update_counts()
        self._status_bar.showMessage(f"Loaded {len(apps)} total items.", 4000)

        if self._proxy.rowCount() > 0:
            self._table.selectRow(0)
        else:
            self._update_details(None)

    def _on_scan_failed(self, error: str) -> None:
        self._loading_bar.setVisible(False)
        self._refresh_btn.setEnabled(True)
        self._status_bar.showMessage(f"Scan error: {error}")
        QtWidgets.QMessageBox.warning(self, "Scan Failed", f"Could not scan installed applications:\n{error}")

    # ------------------------------------------------------------------ Filtering
    def _on_filter_changed(self, text: str) -> None:
        self._proxy.set_query(text)
        self._update_counts()

    def _on_view_mode_changed(self, _index: int) -> None:
        mode = self._view_combo.currentData()
        if isinstance(mode, ViewMode):
            self._proxy.set_view_mode(mode)
        self._update_counts()

    def _set_source_filter(self, kind: SourceKind | None) -> None:
        self._proxy.set_source_filter(kind)
        self._update_counts()

    def _update_counts(self) -> None:
        visible = self._proxy.visible_apps()
        total_bytes = sum(a.size_bytes for a in visible)
        label = f"{len(visible)} shown"
        if total_bytes > 0:
            label += f" · {format_size(total_bytes)}"
        self._summary_badge.setText(label)

    # ------------------------------------------------------------------ Selection & details
    def _selected_app(self) -> AppEntry | None:
        idx = self._table.currentIndex()
        if not idx.isValid():
            return None
        src = self._proxy.mapToSource(idx)
        return self._model.app_at(src.row())

    def _on_selection_changed(self, current: QtCore.QModelIndex, _prev: QtCore.QModelIndex) -> None:
        if not current.isValid():
            self._update_details(None)
            return
        src = self._proxy.mapToSource(current)
        self._update_details(self._model.app_at(src.row()))

    def _update_details(self, app: AppEntry | None) -> None:
        self._current_app = app
        if app is None:
            self._det_icon.clear()
            self._det_name.setText("Select an application")
            self._det_source_badge.setVisible(False)
            self._det_protected_badge.setVisible(False)
            self._det_summary.setText("Choose an installed app from the table to inspect or uninstall.")
            for w in (self._meta_pkg, self._meta_ver, self._meta_size, self._meta_date, self._meta_vendor, self._meta_path):
                w.setText("—")
            for b in (self._act_uninstall, self._act_leftovers, self._act_launch, self._act_url):
                b.setEnabled(False)
            return

        icon = self._model.icon_for(app)
        self._det_icon.setPixmap(icon.pixmap(44, 44))
        self._det_name.setText(app.name)
        self._det_source_badge.setText(app.source.value)
        self._det_source_badge.setVisible(True)
        self._det_protected_badge.setVisible(app.is_protected)
        self._det_summary.setText(app.summary or "No description provided.")

        self._meta_pkg.setText(app.uninstall_ref or app.id)
        self._meta_ver.setText(f"{app.version} ({app.arch})" if app.arch and app.version else (app.version or "—"))
        self._meta_size.setText(format_size(app.size_bytes))
        self._meta_date.setText(format_date(app.install_time))
        self._meta_vendor.setText(app.vendor or app.origin or "—")
        loc = app.app_path or app.desktop_file or "System package"
        self._meta_path.setText(loc)

        self._act_uninstall.setText("Uninstall…" if not app.is_protected else "Protected")
        self._act_uninstall.setEnabled(not app.is_protected)
        self._act_leftovers.setEnabled(True)
        self._act_launch.setEnabled(bool(app.exec_cmd))
        self._act_url.setEnabled(bool(app.url and app.url.startswith(("https://", "http://"))))

    # ------------------------------------------------------------------ Actions
    def _on_row_double_clicked(self, _index: QtCore.QModelIndex) -> None:
        app = self._selected_app()
        if app is None:
            return
        if app.is_protected:
            self._scan_leftovers_selected()
        else:
            self._uninstall_selected()

    def _uninstall_selected(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        dlg = UninstallDialog(app, self._model.icon_for(app), leftovers_only=False, parent=self)
        dlg.app_uninstalled.connect(lambda _id: self.refresh_apps())
        dlg.exec()

    def _scan_leftovers_selected(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        dlg = UninstallDialog(app, self._model.icon_for(app), leftovers_only=True, parent=self)
        dlg.exec()

    def _launch_selected(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        ok, msg = launch_application(app)
        self._status_bar.showMessage(msg, 4000)
        if not ok:
            QtWidgets.QMessageBox.warning(self, "Launch Failed", msg)

    def _open_selected_url(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        _, msg = open_url(app.url)
        self._status_bar.showMessage(msg, 4000)

    def _open_orphans_dialog(self) -> None:
        dlg = OrphansDialog(self)
        dlg.cleanup_completed.connect(self.refresh_apps)
        dlg.exec()

    def _show_context_menu(self, pos: QtCore.QPoint) -> None:
        idx = self._table.indexAt(pos)
        if not idx.isValid():
            return
        self._table.setCurrentIndex(idx)
        app = self._selected_app()
        if app is None:
            return

        menu = QtWidgets.QMenu(self)
        uninstall_act = menu.addAction("Uninstall…")
        uninstall_act.setEnabled(not app.is_protected)
        leftover_act = menu.addAction("Scan Leftovers…")
        menu.addSeparator()
        launch_act = menu.addAction("Launch Application")
        launch_act.setEnabled(bool(app.exec_cmd))
        loc_target = app.app_path or app.desktop_file
        loc_act = menu.addAction("Open File / Launcher Location")
        loc_act.setEnabled(bool(loc_target))
        url_act = menu.addAction("Open Project Website")
        url_act.setEnabled(bool(app.url and app.url.startswith(("https://", "http://"))))
        menu.addSeparator()
        copy_pkg_act = menu.addAction("Copy Package Name / ID")
        copy_info_act = menu.addAction("Copy Details")

        chosen = menu.exec(self._table.viewport().mapToGlobal(pos))
        if chosen == uninstall_act:
            self._uninstall_selected()
        elif chosen == leftover_act:
            self._scan_leftovers_selected()
        elif chosen == launch_act:
            self._launch_selected()
        elif chosen == loc_act:
            _, msg = open_path(loc_target)
            self._status_bar.showMessage(msg, 4000)
        elif chosen == url_act:
            self._open_selected_url()
        elif chosen == copy_pkg_act:
            QtWidgets.QApplication.clipboard().setText(app.uninstall_ref or app.id)
            self._status_bar.showMessage("Copied package identifier.", 3000)
        elif chosen == copy_info_act:
            text = (
                f"{app.name}\n"
                f"Source: {app.source.value}\n"
                f"Package: {app.uninstall_ref or app.id}\n"
                f"Version: {app.version or '—'}\n"
                f"Size: {format_size(app.size_bytes)}\n"
                f"Installed: {format_date(app.install_time)}"
            )
            QtWidgets.QApplication.clipboard().setText(text)
            self._status_bar.showMessage("Copied application details.", 3000)

    def _export_visible(self) -> None:
        apps = self._proxy.visible_apps()
        if not apps:
            QtWidgets.QMessageBox.information(self, "Nothing to Export", "No items are currently visible.")
            return
        file_path, selected_filter = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Export Installed Applications",
            str(Path.home() / "installed-applications.html"),
            "HTML Report (*.html);;CSV Spreadsheet (*.csv);;JSON Data (*.json)",
        )
        if not file_path:
            return
        target = Path(file_path)
        try:
            suffix = target.suffix.lower()
            if suffix == ".csv" or "CSV" in selected_filter:
                if suffix != ".csv":
                    target = target.with_suffix(".csv")
                export_csv(apps, target)
            elif suffix == ".json" or "JSON" in selected_filter:
                if suffix != ".json":
                    target = target.with_suffix(".json")
                export_json(apps, target)
            else:
                if suffix not in (".html", ".htm"):
                    target = target.with_suffix(".html")
                export_html(apps, target)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "Export Failed", f"Could not write export file:\n{exc}")
            return
        self._status_bar.showMessage(f"Exported {len(apps)} items to {target}", 5000)
