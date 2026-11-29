"""剪切时的同名处理：二次安装只能忽略；目标已存在可改路径。"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..common.table_sort import SORT_ROLE, SortKeyItem, enable_header_sort


@dataclass
class ConflictRow:
    kind: str  # mapped | exists
    ui_type: str
    model_type: str
    original: str
    user_path: str
    detail: str
    ignore: bool = False


class CutConflictDialog(QDialog):
    def __init__(self, rows: list[ConflictRow], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("同名文件")
        self.resize(980, 460)
        self._rows = rows

        tip = QLabel(
            "二次安装（映射里已有同类型同原名）只能勾选忽略，不能改路径再装。"
            "目标文件已存在时，可以改路径和名称，或勾选忽略。"
            "点确定后会再次检查；仍有问题会留在这个窗口。"
        )
        tip.setWordWrap(True)

        self.table = QTableWidget(len(rows), 5)
        self.table.setHorizontalHeaderLabels(["忽略", "原因", "类型", "原名", "路径+名称"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        enable_header_sort(self.table)

        for index, row in enumerate(rows):
            box = QCheckBox()
            box.setChecked(row.ignore)
            mark = SortKeyItem()
            mark.setData(SORT_ROLE, 1 if row.ignore else 0)
            box.toggled.connect(lambda checked, item=mark: item.setData(SORT_ROLE, 1 if checked else 0))
            self.table.setItem(index, 0, mark)
            holder = QWidget()
            lay = QVBoxLayout(holder)
            lay.setContentsMargins(8, 0, 0, 0)
            lay.addWidget(box)
            self.table.setCellWidget(index, 0, holder)

            reason = QTableWidgetItem(row.detail)
            reason.setFlags(reason.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if row.kind == "mapped":
                reason.setForeground(QColor("#e11d48"))
            self.table.setItem(index, 1, reason)

            typ = QTableWidgetItem(row.model_type)
            typ.setFlags(typ.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(index, 2, typ)

            original = QTableWidgetItem(row.original)
            original.setFlags(original.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(index, 3, original)

            path_item = QTableWidgetItem(row.user_path)
            path_item.setData(Qt.ItemDataRole.UserRole, row.kind)
            path_item.setData(Qt.ItemDataRole.UserRole + 1, row.ui_type)
            if row.kind == "mapped":
                path_item.setFlags(path_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(index, 4, path_item)

        self.table.resizeColumnsToContents()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("关闭")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(tip)
        layout.addWidget(self.table, stretch=1)
        layout.addWidget(buttons)

    def result_rows(self) -> list[ConflictRow]:
        result: list[ConflictRow] = []
        for index in range(self.table.rowCount()):
            path_item = self.table.item(index, 4)
            reason = self.table.item(index, 1)
            typ = self.table.item(index, 2)
            original = self.table.item(index, 3)
            holder = self.table.cellWidget(index, 0)
            checked = False
            if holder is not None:
                box = holder.findChild(QCheckBox)
                checked = bool(box and box.isChecked())
            path = path_item.text().strip().replace("\\", "/") if path_item else ""
            result.append(
                ConflictRow(
                    kind=str(path_item.data(Qt.ItemDataRole.UserRole) or "") if path_item else "",
                    ui_type=str(path_item.data(Qt.ItemDataRole.UserRole + 1) or "") if path_item else "",
                    model_type=typ.text() if typ else "",
                    original=original.text() if original else "",
                    user_path=path,
                    detail=reason.text() if reason else "",
                    ignore=checked,
                )
            )
        return result
