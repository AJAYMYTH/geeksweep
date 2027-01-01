"""Cleanup Tools dialog: unused DNF5 deps, unused Flatpak runtimes, orphaned ~/.var/app data."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from ..actions import open_path
from ..models import OrphanItem, format_size
from ..workers import CleanOrphansWorker, ScanOrphansWorker

_KIND_LABELS = {
    "all": "All",
    "dnf_unneeded": "Unused DNF5 Deps",
    "flatpak_unused": "Unused Flatpak Runtimes",
    "flatpak_data": "Orphaned ~/.var/app Data",
}


class OrphansDialog(QtWidgets.QDialog):
    cleanup_completed = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cleanup Tools — Orphans & Leftover Data")
        self.resize(820, 560)
        self._all_items: list[OrphanItem] = []
        self._active_kind = "all"
        self._workers: list[QtCore.QThread] = []

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QtWidgets.QLabel("Cleanup Tools")
        title.setObjectName("appTitle")
        layout.addWidget(title)

        warn = QtWidgets.QLabel(
            "Review every item carefully before removing. DNF5 may list libraries you installed "
            "manually or rely on (for example Python/Qt bindings), and some ~/.var/app folders "
            "hold browser policies. Nothing is pre-selected."
        )
        warn.setWordWrap(True)
        warn.setStyleSheet(
            "padding: 9px 12px; border-radius: 7px; "
            "background: rgba(245, 158, 11, 0.14); border: 1px solid rgba(245, 158, 11, 0.45);"
        )
        layout.addWidget(warn)

        filter_row = QtWidgets.QHBoxLayout()
        self._kind_group = QtWidgets.QButtonGroup(self)
        self._kind_group.setExclusive(True)
        for kind_key, label in _KIND_LABELS.items():
            btn = QtWidgets.QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("class", "filterChip")
            if kind_key == "all":
                btn.setChecked(True)
            btn.clicked.connect(lambda _=False, k=kind_key: self._set_kind(k))
            self._kind_group.addButton(btn)
            filter_row.addWidget(btn)
        filter_row.addStretch(1)
        self._rescan_btn = QtWidgets.QPushButton("Rescan")
        self._rescan_btn.setObjectName("secondaryButton")
        self._rescan_btn.clicked.connect(self._start_scan)
        filter_row.addWidget(self._rescan_btn)
        layout.addLayout(filter_row)

        self._bar = QtWidgets.QProgressBar()
        self._bar.setRange(0, 0)
        self._bar.setFixedHeight(6)
        layout.addWidget(self._bar)

        self._tree = QtWidgets.QTreeWidget()
        self._tree.setHeaderLabels(["Item", "Type", "Size", "Notes"])
        self._tree.setRootIsDecorated(False)
        hdr = self._tree.header()
        hdr.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self._tree.itemChanged.connect(self._update_summary)
        self._tree.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._show_context)
        layout.addWidget(self._tree, 1)

        self._log = QtWidgets.QPlainTextEdit()
        self._log.setObjectName("logOutput")
        self._log.setReadOnly(True)
        self._log.setMaximumHeight(110)
        self._log.setVisible(False)
        layout.addWidget(self._log)

        footer = QtWidgets.QHBoxLayout()
        self._summary_lbl = QtWidgets.QLabel("Scanning…")
        self._summary_lbl.setObjectName("mutedText")
        footer.addWidget(self._summary_lbl, 1)

        close_btn = QtWidgets.QPushButton("Close")
        close_btn.setObjectName("secondaryButton")
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)

        self._clean_btn = QtWidgets.QPushButton("Remove Selected")
        self._clean_btn.setObjectName("dangerButton")
        self._clean_btn.setEnabled(False)
        self._clean_btn.clicked.connect(self._start_clean)
        footer.addWidget(self._clean_btn)
        layout.addLayout(footer)

        self._start_scan()

    def _track(self, worker: QtCore.QThread) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda: self._release(worker))

    def _release(self, worker: QtCore.QThread) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        worker.deleteLater()

    def _start_scan(self) -> None:
        self._bar.setVisible(True)
        self._bar.setRange(0, 0)
        self._rescan_btn.setEnabled(False)
        self._clean_btn.setEnabled(False)
        self._summary_lbl.setText("Scanning for unused packages and orphaned data…")
        worker = ScanOrphansWorker(self)
        worker.finished_orphans.connect(self._on_scan_done)
        self._track(worker)
        worker.start()

    def _on_scan_done(self, items: list[OrphanItem]) -> None:
        self._bar.setVisible(False)
        self._rescan_btn.setEnabled(True)
        self._all_items = items
        self._populate()

    def _set_kind(self, kind: str) -> None:
        self._active_kind = kind
        self._populate()

    def _populate(self) -> None:
        self._tree.blockSignals(True)
        self._tree.clear()
        for item in self._all_items:
            if self._active_kind != "all" and item.kind != self._active_kind:
                continue
            row = QtWidgets.QTreeWidgetItem(
                [
                    item.name,
                    _KIND_LABELS.get(item.kind, item.kind),
                    format_size(item.size_bytes),
                    item.description,
                ]
            )
            row.setFlags(row.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(0, QtCore.Qt.CheckState.Unchecked)
            row.setData(0, QtCore.Qt.ItemDataRole.UserRole, item)
            row.setTextAlignment(2, QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
            self._tree.addTopLevelItem(row)
        self._tree.blockSignals(False)
        self._update_summary()

    def _selected_items(self) -> list[OrphanItem]:
        chosen: list[OrphanItem] = []
        for i in range(self._tree.topLevelItemCount()):
            row = self._tree.topLevelItem(i)
            if row.checkState(0) == QtCore.Qt.CheckState.Checked:
                chosen.append(row.data(0, QtCore.Qt.ItemDataRole.UserRole))
        return chosen

    def _update_summary(self) -> None:
        selected = self._selected_items()
        if selected:
            total = sum(i.size_bytes for i in selected)
            self._summary_lbl.setText(f"{len(selected)} selected · {format_size(total)}")
            self._clean_btn.setEnabled(True)
        else:
            self._summary_lbl.setText(f"{self._tree.topLevelItemCount()} item(s) shown · 0 selected")
            self._clean_btn.setEnabled(False)

    def _show_context(self, pos: QtCore.QPoint) -> None:
        row = self._tree.itemAt(pos)
        if row is None:
            return
        item: OrphanItem = row.data(0, QtCore.Qt.ItemDataRole.UserRole)
        if not item.path:
            return
        menu = QtWidgets.QMenu(self)
        open_act = menu.addAction("Open Folder")
        if menu.exec(self._tree.viewport().mapToGlobal(pos)) == open_act:
            open_path(item.path)

    def _start_clean(self) -> None:
        selected = self._selected_items()
        if not selected:
            return
        total = format_size(sum(i.size_bytes for i in selected))
        reply = QtWidgets.QMessageBox.question(
            self,
            "Confirm Cleanup",
            f"Proceed with removing {len(selected)} selected item(s) ({total})?\n\n"
            "• DNF5 packages run via pkexec dnf5 remove\n"
            "• ~/.var/app folders are moved to Trash (recoverable)",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.Cancel,
            QtWidgets.QMessageBox.StandardButton.Cancel,
        )
        if reply != QtWidgets.QMessageBox.StandardButton.Yes:
            return

        self._log.setVisible(True)
        self._log.clear()
        self._bar.setVisible(True)
        self._bar.setRange(0, 0)
        self._clean_btn.setEnabled(False)

        worker = CleanOrphansWorker(selected, self)
        worker.log_line.connect(self._log.appendPlainText)
        worker.finished_clean.connect(self._on_clean_done)
        self._track(worker)
        worker.start()

    def _on_clean_done(self, ok: bool, msg: str) -> None:
        self._bar.setVisible(False)
        self.cleanup_completed.emit()
        self._summary_lbl.setText("Cleanup done." if ok else f"Partial cleanup: {msg}")
        self._start_scan()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        for worker in list(self._workers):
            if worker.isRunning():
                worker.wait(3000)
        super().closeEvent(event)
