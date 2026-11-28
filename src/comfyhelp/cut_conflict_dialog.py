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
        self._checks: list[QCheckBox] = []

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

        for index, row in enumerate(rows):
            box = QCheckBox()
            box.setChecked(row.ignore)
            holder = QWidget()
            lay = QVBoxLayout(holder)
            lay.setContentsMargins(8, 0, 0, 0)
            lay.addWidget(box)
            self.table.setCellWidget(index, 0, holder)
            self._checks.append(box)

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
        for index, row in enumerate(self._rows):
            path_item = self.table.item(index, 4)
            path = path_item.text().strip().replace("\\", "/") if path_item else row.user_path
            result.append(
                ConflictRow(
                    kind=row.kind,
                    ui_type=row.ui_type,
                    model_type=row.model_type,
                    original=row.original,
                    user_path=path,
                    detail=row.detail,
                    ignore=self._checks[index].isChecked(),
                )
            )
        return result
