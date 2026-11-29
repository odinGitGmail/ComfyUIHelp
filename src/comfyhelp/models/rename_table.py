"""可拖入文件名的改名表格（仅取文件名，不移动文件）。"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
)

from ..common.table_sort import SortKeyItem, enable_header_sort


@dataclass
class RowItem:
    original: str
    renamed: str
    ignored: bool = False


class RenameTable(QTableWidget):
    """三列：忽略 | 原名 | 修改名。拖入文件只提取文件名。"""

    _COL_IGNORE = 0
    _COL_ORIGINAL = 1
    _COL_RENAMED = 2

    rows_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(0, 3, parent)
        self.setHorizontalHeaderLabels(["忽略", "原名", "修改名"])
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        enable_header_sort(self)
        self._error_originals: set[str] = set()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        names: list[str] = []
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if not local:
                continue
            # 只要文件名，与真实文件路径无关
            name = local.replace("\\", "/").rstrip("/").split("/")[-1]
            if name:
                names.append(name)
        for name in names:
            self.add_filename(name)
        event.acceptProposedAction()
        self.rows_changed.emit()

    def add_filename(self, filename: str) -> None:
        # 同类型下原名去重
        for row in range(self.rowCount()):
            item = self.item(row, self._COL_ORIGINAL)
            if item and item.text() == filename:
                return
        row = self.rowCount()
        self.insertRow(row)
        self.setItem(row, self._COL_IGNORE, self._ignore_item(filename.lower().endswith(".txt")))
        original = QTableWidgetItem(filename)
        original.setFlags(original.flags() & ~Qt.ItemFlag.ItemIsEditable)
        renamed = QTableWidgetItem(filename)
        self.setItem(row, self._COL_ORIGINAL, original)
        self.setItem(row, self._COL_RENAMED, renamed)

    def clear_rows(self) -> None:
        self.setRowCount(0)
        self.rows_changed.emit()

    def remove_selected(self) -> None:
        rows = sorted({i.row() for i in self.selectedIndexes()}, reverse=True)
        for row in rows:
            self.removeRow(row)
        if rows:
            self.rows_changed.emit()

    def load_rows(self, rows: list[RowItem]) -> None:
        self.setRowCount(0)
        for row in rows:
            r = self.rowCount()
            self.insertRow(r)
            self.setItem(r, self._COL_IGNORE, self._ignore_item(row.ignored))
            original = QTableWidgetItem(row.original)
            original.setFlags(original.flags() & ~Qt.ItemFlag.ItemIsEditable)
            renamed = QTableWidgetItem(row.renamed)
            self.setItem(r, self._COL_ORIGINAL, original)
            self.setItem(r, self._COL_RENAMED, renamed)
        self._paint_errors()
        self.rows_changed.emit()

    def set_error_originals(self, names: set[str]) -> None:
        self._error_originals = set(names)
        self._paint_errors()

    def _paint_errors(self) -> None:
        bad = QBrush(QColor("#7f1d1d"))
        normal = QBrush()
        for row in range(self.rowCount()):
            original = self.item(row, self._COL_ORIGINAL)
            renamed = self.item(row, self._COL_RENAMED)
            if original is None or renamed is None:
                continue
            renamed.setBackground(bad if original.text() in self._error_originals else normal)

    def collect_rows(self) -> list[RowItem]:
        result: list[RowItem] = []
        for row in range(self.rowCount()):
            mark = self.item(row, self._COL_IGNORE)
            o = self.item(row, self._COL_ORIGINAL)
            n = self.item(row, self._COL_RENAMED)
            original = o.text().strip() if o else ""
            renamed = n.text().strip() if n else ""
            ignored = bool(mark and mark.checkState() == Qt.CheckState.Checked)
            if original and renamed:
                result.append(
                    RowItem(original=original, renamed=renamed.replace("\\", "/"), ignored=ignored)
                )
        return result

    def _ignore_item(self, ignored: bool) -> QTableWidgetItem:
        item = SortKeyItem()
        item.setFlags(
            Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        )
        item.setCheckState(Qt.CheckState.Checked if ignored else Qt.CheckState.Unchecked)
        return item
