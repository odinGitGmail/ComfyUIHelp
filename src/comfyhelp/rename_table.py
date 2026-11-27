"""可拖入文件名的改名表格（仅取文件名，不移动文件）。"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
)


@dataclass
class RowItem:
    original: str
    renamed: str


class RenameTable(QTableWidget):
    """两列：原名 | 修改名。拖入文件只提取文件名。"""

    rows_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(0, 2, parent)
        self.setHorizontalHeaderLabels(["原名", "修改名"])
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)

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
            item = self.item(row, 0)
            if item and item.text() == filename:
                return
        row = self.rowCount()
        self.insertRow(row)
        original = QTableWidgetItem(filename)
        original.setFlags(original.flags() & ~Qt.ItemFlag.ItemIsEditable)
        renamed = QTableWidgetItem(filename)
        self.setItem(row, 0, original)
        self.setItem(row, 1, renamed)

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
            original = QTableWidgetItem(row.original)
            original.setFlags(original.flags() & ~Qt.ItemFlag.ItemIsEditable)
            renamed = QTableWidgetItem(row.renamed)
            self.setItem(r, 0, original)
            self.setItem(r, 1, renamed)
        self.rows_changed.emit()

    def collect_rows(self) -> list[RowItem]:
        result: list[RowItem] = []
        for row in range(self.rowCount()):
            o = self.item(row, 0)
            n = self.item(row, 1)
            original = o.text().strip() if o else ""
            renamed = n.text().strip() if n else ""
            if original and renamed:
                result.append(RowItem(original=original, renamed=renamed.replace("\\", "/")))
        return result
