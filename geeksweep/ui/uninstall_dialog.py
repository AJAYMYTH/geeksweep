"""Geek Uninstaller-style 3-step uninstall & leftover cleanup dialog."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from ..actions import open_path
from ..models import AppEntry, LeftoverItem, RemovalPreview, format_size
from ..workers import (
    LeftoverCleanWorker,
    LeftoverScanWorker,
    PreviewRemovalWorker,
    UninstallWorker,
)


class UninstallDialog(QtWidgets.QDialog):
    """Handles: (0) Preview & Confirm, (1) Live Uninstall, (2) Leftover Scanner & Cleanup."""

    app_uninstalled = QtCore.Signal(str)

    def __init__(
        self,
        app: AppEntry,
        icon: QtGui.QIcon,
        *,
        leftovers_only: bool = False,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._app = app
        self._icon = icon
        self._leftovers_only = leftovers_only
        self._leftovers: list[LeftoverItem] = []
        self._uninstalled_ok = False
        self._active_workers: list[QtCore.QThread] = []

        mode_title = "Scan Leftovers" if leftovers_only else "Uninstall"
        self.setWindowTitle(f"{mode_title} — {app.name}")
        self.resize(740, 540)
        self.setModal(True)

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # Header shared across steps
        header = QtWidgets.QHBoxLayout()
        header.setSpacing(12)
        icon_label = QtWidgets.QLabel()
        icon_label.setPixmap(icon.pixmap(40, 40))
        icon_label.setFixedSize(44, 44)
        header.addWidget(icon_label)

        title_col = QtWidgets.QVBoxLayout()
        title_col.setSpacing(2)
        self._header_title = QtWidgets.QLabel(app.name)
        self._header_title.setObjectName("appTitle")
        self._header_sub = QtWidgets.QLabel(
            f"{app.source.value} · {app.uninstall_ref or app.id}"
        )
        self._header_sub.setObjectName("mutedText")
        title_col.addWidget(self._header_title)
        title_col.addWidget(self._header_sub)
        header.addLayout(title_col, 1)

        self._step_badge = QtWidgets.QLabel()
        self._step_badge.setObjectName("summaryBadge")
        header.addWidget(self._step_badge)
        root.addLayout(header)

        # Stacked pages
        self._stack = QtWidgets.QStackedWidget()
        root.addWidget(self._stack, 1)

        self._build_preview_page()
        self._build_progress_page()
        self._build_leftover_page()

        if leftovers_only:
            self._start_leftover_scan()
        else:
            self._start_preview()

    def _track(self, worker: QtCore.QThread) -> None:
        self._active_workers.append(worker)
        worker.finished.connect(lambda: self._cleanup_worker(worker))

    def _cleanup_worker(self, worker: QtCore.QThread) -> None:
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        worker.deleteLater()

    # ------------------------------------------------------------------ Page 0
    def _build_preview_page(self) -> None:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)

        self._preview_banner = QtWidgets.QLabel()
        self._preview_banner.setWordWrap(True)
        self._preview_banner.setVisible(False)
        self._preview_banner.setStyleSheet(
            "padding: 10px 12px; border-radius: 7px; "
            "background: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.45);"
        )
        layout.addWidget(self._preview_banner)

        cmd_label = QtWidgets.QLabel("Command to run:")
        cmd_label.setObjectName("sectionHeading")
        layout.addWidget(cmd_label)

        self._cmd_box = QtWidgets.QLineEdit("Analyzing removal impact…")
        self._cmd_box.setReadOnly(True)
        self._cmd_box.setFont(QtGui.QFont("monospace", 10))
        layout.addWidget(self._cmd_box)

        pkg_label = QtWidgets.QLabel("Items that will be removed:")
        pkg_label.setObjectName("sectionHeading")
        layout.addWidget(pkg_label)

        self._preview_progress = QtWidgets.QProgressBar()
        self._preview_progress.setRange(0, 0)
        self._preview_progress.setFixedHeight(6)
        layout.addWidget(self._preview_progress)

        self._preview_tree = QtWidgets.QTreeWidget()
        self._preview_tree.setHeaderLabels(["Item / Package", "Role"])
        self._preview_tree.setRootIsDecorated(False)
        self._preview_tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self._preview_tree.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self._preview_tree, 1)

        self._freed_label = QtWidgets.QLabel("")
        self._freed_label.setObjectName("mutedText")
        layout.addWidget(self._freed_label)

        btns = QtWidgets.QHBoxLayout()
        self._scan_after_check = QtWidgets.QCheckBox("Automatically scan for leftover user files afterward")
        self._scan_after_check.setChecked(True)
        btns.addWidget(self._scan_after_check, 1)

        self._preview_cancel_btn = QtWidgets.QPushButton("Cancel")
        self._preview_cancel_btn.setObjectName("secondaryButton")
        self._preview_cancel_btn.clicked.connect(self.reject)
        btns.addWidget(self._preview_cancel_btn)

        self._confirm_uninstall_btn = QtWidgets.QPushButton("Uninstall")
        self._confirm_uninstall_btn.setObjectName("dangerButton")
        self._confirm_uninstall_btn.setEnabled(False)
        self._confirm_uninstall_btn.clicked.connect(self._start_uninstall)
        btns.addWidget(self._confirm_uninstall_btn)

        layout.addLayout(btns)
        self._stack.addWidget(page)

    def _start_preview(self) -> None:
        self._step_badge.setText("Step 1 of 3 · Preview")
        self._stack.setCurrentIndex(0)
        worker = PreviewRemovalWorker(self._app, self)
        worker.finished_preview.connect(self._on_preview_ready)
        self._track(worker)
        worker.start()

    def _on_preview_ready(self, preview: RemovalPreview) -> None:
        self._preview_progress.setVisible(False)
        self._cmd_box.setText(preview.command_display)
        self._preview_tree.clear()

        if preview.removing_packages:
            for label, kind in preview.removing_packages:
                item = QtWidgets.QTreeWidgetItem([label, kind])
                if kind == "Dependent package":
                    item.setForeground(1, QtGui.QColor("#ef4444"))
                self._preview_tree.addTopLevelItem(item)
        else:
            self._preview_tree.addTopLevelItem(
                QtWidgets.QTreeWidgetItem([self._app.name, "No extra items reported"])
            )

        if preview.freed_bytes > 0:
            self._freed_label.setText(
                f"Estimated space freed: {format_size(preview.freed_bytes)}"
                + (" · Admin password will be requested via polkit." if preview.requires_auth else "")
            )
        elif preview.requires_auth:
            self._freed_label.setText("Admin password will be requested via polkit.")

        messages: list[str] = []
        if preview.blocked:
            messages.append(preview.block_reason or "This package cannot be removed safely.")
        messages.extend(preview.warnings)

        if messages:
            self._preview_banner.setText("\n".join(messages))
            self._preview_banner.setVisible(True)

        self._confirm_uninstall_btn.setEnabled(not preview.blocked)

    # ------------------------------------------------------------------ Page 1
    def _build_progress_page(self) -> None:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)

        self._run_status = QtWidgets.QLabel("Uninstalling application…")
        self._run_status.setStyleSheet("font-weight: 600;")
        layout.addWidget(self._run_status)

        self._run_bar = QtWidgets.QProgressBar()
        self._run_bar.setRange(0, 0)
        self._run_bar.setFixedHeight(8)
        layout.addWidget(self._run_bar)

        self._run_log = QtWidgets.QPlainTextEdit()
        self._run_log.setObjectName("logOutput")
        self._run_log.setReadOnly(True)
        layout.addWidget(self._run_log, 1)

        btns = QtWidgets.QHBoxLayout()
        btns.addStretch(1)
        self._run_scan_btn = QtWidgets.QPushButton("Scan Leftovers →")
        self._run_scan_btn.setObjectName("secondaryButton")
        self._run_scan_btn.setVisible(False)
        self._run_scan_btn.clicked.connect(self._start_leftover_scan)
        btns.addWidget(self._run_scan_btn)

        self._run_close_btn = QtWidgets.QPushButton("Close")
        self._run_close_btn.setObjectName("secondaryButton")
        self._run_close_btn.setEnabled(False)
        self._run_close_btn.clicked.connect(self.accept)
        btns.addWidget(self._run_close_btn)
        layout.addLayout(btns)

        self._stack.addWidget(page)

    def _start_uninstall(self) -> None:
        self._step_badge.setText("Step 2 of 3 · Removing")
        self._stack.setCurrentIndex(1)
        self._run_log.clear()
        self._run_bar.setRange(0, 0)
        self._run_close_btn.setEnabled(False)
        self._run_scan_btn.setVisible(False)

        worker = UninstallWorker(self._app, self)
        worker.log_line.connect(self._run_log.appendPlainText)
        worker.finished_uninstall.connect(self._on_uninstall_done)
        self._track(worker)
        worker.start()

    def _on_uninstall_done(self, ok: bool, message: str) -> None:
        self._run_bar.setRange(0, 1)
        self._run_bar.setValue(1)
        self._run_close_btn.setEnabled(True)

        if ok:
            self._uninstalled_ok = True
            self.app_uninstalled.emit(self._app.id)
            self._run_status.setText("Uninstall complete.")
            self._run_scan_btn.setVisible(True)
            if self._scan_after_check.isChecked():
                QtCore.QTimer.singleShot(350, self._start_leftover_scan)
        else:
            self._run_status.setText(f"Uninstall did not finish: {message}")
            self._run_scan_btn.setVisible(True)

    # ------------------------------------------------------------------ Page 2
    def _build_leftover_page(self) -> None:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)

        self._leftover_status = QtWidgets.QLabel("Scanning user folders for leftover files…")
        self._leftover_status.setWordWrap(True)
        layout.addWidget(self._leftover_status)

        self._leftover_bar = QtWidgets.QProgressBar()
        self._leftover_bar.setRange(0, 0)
        self._leftover_bar.setFixedHeight(6)
        layout.addWidget(self._leftover_bar)

        select_row = QtWidgets.QHBoxLayout()
        for label, mode in (
            ("Select High Confidence", "high"),
            ("Select All", "all"),
            ("Select None", "none"),
        ):
            btn = QtWidgets.QPushButton(label)
            btn.setObjectName("secondaryButton")
            btn.clicked.connect(lambda _=False, m=mode: self._apply_selection(m))
            select_row.addWidget(btn)
        select_row.addStretch(1)
        self._leftover_total_lbl = QtWidgets.QLabel("")
        self._leftover_total_lbl.setObjectName("mutedText")
        select_row.addWidget(self._leftover_total_lbl)
        layout.addLayout(select_row)

        self._leftover_tree = QtWidgets.QTreeWidget()
        self._leftover_tree.setHeaderLabels(["Path", "Category", "Size", "Confidence", "Reason"])
        self._leftover_tree.setRootIsDecorated(False)
        hdr = self._leftover_tree.header()
        hdr.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self._leftover_tree.itemChanged.connect(self._update_leftover_summary)
        self._leftover_tree.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self._leftover_tree.customContextMenuRequested.connect(self._show_leftover_context)
        layout.addWidget(self._leftover_tree, 1)

        self._leftover_log = QtWidgets.QPlainTextEdit()
        self._leftover_log.setObjectName("logOutput")
        self._leftover_log.setReadOnly(True)
        self._leftover_log.setMaximumHeight(90)
        self._leftover_log.setVisible(False)
        layout.addWidget(self._leftover_log)

        btns = QtWidgets.QHBoxLayout()
        self._trash_checkbox = QtWidgets.QCheckBox("Move to Trash (recommended, recoverable)")
        self._trash_checkbox.setChecked(True)
        btns.addWidget(self._trash_checkbox, 1)

        self._leftover_finish_btn = QtWidgets.QPushButton("Finish")
        self._leftover_finish_btn.setObjectName("secondaryButton")
        self._leftover_finish_btn.clicked.connect(self.accept)
        btns.addWidget(self._leftover_finish_btn)

        self._leftover_clean_btn = QtWidgets.QPushButton("Clean Selected")
        self._leftover_clean_btn.setObjectName("dangerButton")
        self._leftover_clean_btn.setEnabled(False)
        self._leftover_clean_btn.clicked.connect(self._start_leftover_clean)
        btns.addWidget(self._leftover_clean_btn)
        layout.addLayout(btns)

        self._stack.addWidget(page)

    def _start_leftover_scan(self) -> None:
        self._step_badge.setText(
            "Leftover Scanner" if self._leftovers_only else "Step 3 of 3 · Leftovers"
        )
        self._stack.setCurrentIndex(2)
        self._leftover_bar.setVisible(True)
        self._leftover_bar.setRange(0, 0)
        self._leftover_tree.clear()
        self._leftover_clean_btn.setEnabled(False)
        self._leftover_status.setText(
            "Scanning ~/.config, ~/.local/share, ~/.cache, ~/.local/state, ~/.var/app, and dot-folders…"
        )

        worker = LeftoverScanWorker(self._app, self)
        worker.finished_leftovers.connect(self._on_leftovers_ready)
        self._track(worker)
        worker.start()

    def _on_leftovers_ready(self, items: list[LeftoverItem]) -> None:
        self._leftover_bar.setVisible(False)
        self._leftovers = items
        self._leftover_tree.blockSignals(True)
        self._leftover_tree.clear()

        for entry in items:
            row = QtWidgets.QTreeWidgetItem(
                [
                    entry.path,
                    entry.category,
                    format_size(entry.size_bytes),
                    entry.confidence.capitalize(),
                    entry.reason,
                ]
            )
            row.setFlags(row.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(
                0,
                QtCore.Qt.CheckState.Checked if entry.selected else QtCore.Qt.CheckState.Unchecked,
            )
            row.setData(0, QtCore.Qt.ItemDataRole.UserRole, entry)
            row.setTextAlignment(2, QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
            if entry.confidence == "high":
                row.setForeground(3, QtGui.QColor("#22c55e"))
            else:
                row.setForeground(3, QtGui.QColor("#f59e0b"))
            self._leftover_tree.addTopLevelItem(row)

        self._leftover_tree.blockSignals(False)
        if not items:
            self._leftover_status.setText("No leftover user files or folders were found. Clean system!")
        else:
            high_count = sum(1 for i in items if i.confidence == "high")
            med_count = len(items) - high_count
            self._leftover_status.setText(
                f"Found {len(items)} leftover item(s) ({high_count} high-confidence pre-selected, "
                f"{med_count} similar-name unchecked — review carefully before cleaning)."
            )
        self._update_leftover_summary()

    def _apply_selection(self, mode: str) -> None:
        self._leftover_tree.blockSignals(True)
        for i in range(self._leftover_tree.topLevelItemCount()):
            row = self._leftover_tree.topLevelItem(i)
            item: LeftoverItem = row.data(0, QtCore.Qt.ItemDataRole.UserRole)
            if mode == "all":
                checked = True
            elif mode == "none":
                checked = False
            else:
                checked = item.confidence == "high"
            row.setCheckState(0, QtCore.Qt.CheckState.Checked if checked else QtCore.Qt.CheckState.Unchecked)
        self._leftover_tree.blockSignals(False)
        self._update_leftover_summary()

    def _selected_leftovers(self) -> list[LeftoverItem]:
        selected: list[LeftoverItem] = []
        for i in range(self._leftover_tree.topLevelItemCount()):
            row = self._leftover_tree.topLevelItem(i)
            if row.checkState(0) == QtCore.Qt.CheckState.Checked:
                selected.append(row.data(0, QtCore.Qt.ItemDataRole.UserRole))
        return selected

    def _update_leftover_summary(self) -> None:
        selected = self._selected_leftovers()
        total_bytes = sum(i.size_bytes for i in selected)
        if selected:
            self._leftover_total_lbl.setText(
                f"{len(selected)} selected · {format_size(total_bytes)}"
            )
            self._leftover_clean_btn.setEnabled(True)
        else:
            self._leftover_total_lbl.setText("0 selected")
            self._leftover_clean_btn.setEnabled(False)

    def _show_leftover_context(self, pos: QtCore.QPoint) -> None:
        row = self._leftover_tree.itemAt(pos)
        if row is None:
            return
        item: LeftoverItem = row.data(0, QtCore.Qt.ItemDataRole.UserRole)
        menu = QtWidgets.QMenu(self)
        open_act = menu.addAction("Open Containing Folder")
        copy_act = menu.addAction("Copy Path")
        chosen = menu.exec(self._leftover_tree.viewport().mapToGlobal(pos))
        if chosen == open_act:
            open_path(item.path)
        elif chosen == copy_act:
            QtWidgets.QApplication.clipboard().setText(item.path)

    def _start_leftover_clean(self) -> None:
        selected = self._selected_leftovers()
        if not selected:
            return
        permanent = not self._trash_checkbox.isChecked()
        if permanent:
            reply = QtWidgets.QMessageBox.warning(
                self,
                "Confirm Permanent Deletion",
                f"Permanently delete {len(selected)} selected item(s)?\nThis cannot be undone.",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.Cancel,
                QtWidgets.QMessageBox.StandardButton.Cancel,
            )
            if reply != QtWidgets.QMessageBox.StandardButton.Yes:
                return

        self._leftover_log.setVisible(True)
        self._leftover_log.clear()
        self._leftover_bar.setVisible(True)
        self._leftover_bar.setRange(0, 0)
        self._leftover_clean_btn.setEnabled(False)

        worker = LeftoverCleanWorker(
            [i.path for i in selected],
            permanent=permanent,
            parent=self,
        )
        worker.log_line.connect(self._leftover_log.appendPlainText)
        worker.finished_clean.connect(self._on_leftover_clean_done)
        self._track(worker)
        worker.start()

    def _on_leftover_clean_done(self, ok_count: int, fail_count: int) -> None:
        self._leftover_bar.setVisible(False)
        self._leftover_status.setText(
            f"Cleanup finished: {ok_count} removed, {fail_count} failed."
        )
        # Re-scan so the remaining list reflects actual disk state.
        worker = LeftoverScanWorker(self._app, self)
        worker.finished_leftovers.connect(self._refresh_remaining_after_clean)
        self._track(worker)
        worker.start()

    def _refresh_remaining_after_clean(self, items: list[LeftoverItem]) -> None:
        self._leftovers = items
        self._leftover_tree.blockSignals(True)
        self._leftover_tree.clear()
        for entry in items:
            row = QtWidgets.QTreeWidgetItem(
                [
                    entry.path,
                    entry.category,
                    format_size(entry.size_bytes),
                    entry.confidence.capitalize(),
                    entry.reason,
                ]
            )
            row.setFlags(row.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(0, QtCore.Qt.CheckState.Unchecked)
            row.setData(0, QtCore.Qt.ItemDataRole.UserRole, entry)
            self._leftover_tree.addTopLevelItem(row)
        self._leftover_tree.blockSignals(False)
        self._update_leftover_summary()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if any(w.isRunning() for w in self._active_workers):
            reply = QtWidgets.QMessageBox.question(
                self,
                "Operation Running",
                "An operation is still running in the background. Close this window anyway?",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No,
            )
            if reply != QtWidgets.QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        super().closeEvent(event)
