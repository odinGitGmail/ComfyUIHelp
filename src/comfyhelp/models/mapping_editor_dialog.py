"""查看、修改、删除映射记录。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..common.config import AppSettings
from ..common.i18n import t
from .local_store import LibraryRecord, norm_dir
from .mapping import MapEntry, load_mapping, model_file_path, save_mapping
from ..common.table_sort import SortKeyItem, enable_header_sort


class MappingEditorDialog(QDialog):
    def __init__(
        self,
        settings: AppSettings,
        libraries: list[LibraryRecord] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("修改映射"))
        self.resize(980, 520)
        self._settings = settings
        self._libraries = list(libraries or [])

        tip = QLabel(
            "勾选后点「删除选中」可批量删除。会询问是否同时删除模型文件；"
            "选「是」时按内部或外部位置查找，找不到就跳过。"
        )
        tip.setWordWrap(True)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", t("位置"), t("类型"), t("原名"), t("修改名")])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 36)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        enable_header_sort(self.table)

        for entry in load_mapping():
            self._append_row(entry)

        buttons = QHBoxLayout()
        btn_del = QPushButton(t("删除选中"))
        btn_del.clicked.connect(self._delete_checked)
        buttons.addWidget(btn_del)
        buttons.addStretch(1)

        box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Close
        )
        box.button(QDialogButtonBox.StandardButton.Save).setText(t("保存"))
        box.button(QDialogButtonBox.StandardButton.Close).setText(t("关闭"))
        box.accepted.connect(self._save)
        box.rejected.connect(self.reject)
        buttons.addWidget(box)

        layout = QVBoxLayout(self)
        layout.addWidget(tip)
        layout.addWidget(self.table, stretch=1)
        layout.addLayout(buttons)

    def _append_row(self, entry: MapEntry) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)

        check = SortKeyItem()
        check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        check.setCheckState(Qt.CheckState.Unchecked)
        check.setData(Qt.ItemDataRole.UserRole, entry.disk_path or entry.renamed)
        self.table.setItem(row, 0, check)

        combo = QComboBox()
        combo.addItem("内部", "")
        for lib in self._libraries:
            combo.addItem(f"外部 · {lib.path}", lib.path)
        if entry.location != "external":
            combo.setCurrentIndex(0)
        else:
            target = norm_dir(entry.library_path)
            found = False
            for index in range(combo.count()):
                if norm_dir(str(combo.itemData(index) or "")) == target and target:
                    combo.setCurrentIndex(index)
                    found = True
                    break
            if not found and combo.count() > 1 and not target:
                combo.setCurrentIndex(1)
        holder = QWidget()
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.addWidget(combo)
        self.table.setCellWidget(row, 1, holder)

        self.table.setItem(row, 2, QTableWidgetItem(entry.type))
        self.table.setItem(row, 3, QTableWidgetItem(entry.original))
        self.table.setItem(row, 4, QTableWidgetItem(entry.renamed))

    def _combo_at(self, row: int) -> QComboBox | None:
        holder = self.table.cellWidget(row, 1)
        if holder is None:
            return None
        combo = holder.findChild(QComboBox)
        return combo

    def _entry_at(self, row: int) -> MapEntry | None:
        check = self.table.item(row, 0)
        typ = (self.table.item(row, 2).text() if self.table.item(row, 2) else "").strip()
        original = (self.table.item(row, 3).text() if self.table.item(row, 3) else "").strip()
        renamed = (self.table.item(row, 4).text() if self.table.item(row, 4) else "").strip()
        renamed = renamed.replace("\\", "/")
        combo = self._combo_at(row)
        library_path = str(combo.currentData() or "").strip() if combo else ""
        location = "external" if library_path else "internal"
        disk_path = ""
        if check is not None:
            stored = check.data(Qt.ItemDataRole.UserRole)
            disk_path = str(stored or "").replace("\\", "/")
        if not typ or not original or not renamed:
            return None
        return MapEntry(
            type=typ,
            original=original,
            renamed=renamed,
            location=location,
            disk_path=disk_path or renamed,
            library_path=library_path,
        )

    def _checked_rows(self) -> list[int]:
        rows: list[int] = []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and item.checkState() == Qt.CheckState.Checked:
                rows.append(row)
        return rows

    def _delete_checked(self) -> None:
        rows = self._checked_rows()
        if not rows:
            QMessageBox.information(self, "提示", "请先勾选要删除的映射。")
            return

        box = QMessageBox(self)
        box.setWindowTitle("删除映射")
        box.setText(f"将删除 {len(rows)} 条映射。是否同时删除对应的模型文件？")
        box.setInformativeText("选「是」时，按内部或外部位置查找文件。找不到的会跳过，不算错误。")
        btn_yes = box.addButton("是，同时删除模型", QMessageBox.ButtonRole.YesRole)
        btn_no = box.addButton("否，只删映射", QMessageBox.ButtonRole.NoRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is not btn_yes and clicked is not btn_no:
            return

        removed_files = 0
        skipped = 0
        if clicked is btn_yes:
            for row in rows:
                entry = self._entry_at(row)
                if entry is None:
                    skipped += 1
                    continue
                path = model_file_path(
                    entry,
                    self._settings.comfyui_dir,
                    self._settings.external_models_dir,
                    [item.path for item in self._libraries],
                )
                if path is None or not path.is_file():
                    skipped += 1
                    continue
                try:
                    path.unlink()
                    removed_files += 1
                except OSError:
                    skipped += 1

        for row in sorted(rows, reverse=True):
            self.table.removeRow(row)

        entries = self._collect(silent=True)
        if entries is None:
            return
        save_mapping(entries)
        if clicked is btn_yes:
            text = f"已删除 {len(rows)} 条映射。删除模型文件 {removed_files} 个，跳过 {skipped} 个。"
        else:
            text = f"已删除 {len(rows)} 条映射，模型文件仍保留。"
        QMessageBox.information(self, "完成", text)

    def _collect(self, silent: bool = False) -> list[MapEntry] | None:
        entries: list[MapEntry] = []
        seen: set[tuple[str, str]] = set()
        for row in range(self.table.rowCount()):
            entry = self._entry_at(row)
            if entry is None:
                if not silent:
                    QMessageBox.warning(self, "提示", f"第 {row + 1} 行有空字段，不能保存。")
                return None
            key = (entry.type.lower(), entry.original.lower())
            if key in seen:
                if not silent:
                    QMessageBox.warning(self, "提示", f"同类型同原名重复：{entry.type} / {entry.original}")
                return None
            seen.add(key)
            entries.append(entry)
        return entries

    def _save(self) -> None:
        entries = self._collect()
        if entries is None:
            return
        save_mapping(entries)
        QMessageBox.information(self, "完成", f"已保存 {len(entries)} 条映射。")
        self.accept()
