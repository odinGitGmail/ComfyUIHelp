"""设置对话框。外部库写入 local.json，结构一旦确定不可改。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from .config import AppSettings
from .folder_catalog import FolderCatalog
from .library_layout import catalog_from_state, ensure_standard_structure
from .local_store import LibraryRecord, LocalState, load_local, norm_dir, save_local


class SettingsDialog(QDialog):
    def __init__(
        self,
        settings: AppSettings,
        parent=None,
        *,
        first_run: bool = False,
        catalog: FolderCatalog | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("首次运行设置" if first_run else "设置")
        self.setMinimumWidth(720)
        self._settings = settings
        self._first_run = first_run
        self._catalog = catalog or FolderCatalog()
        self._state = load_local()
        self._logs: list[str] = []

        self.download_edit = QLineEdit(settings.download_dir)
        self.comfyui_edit = QLineEdit(settings.comfyui_dir)
        self.share_edit = QLineEdit(settings.share_dir)

        form = QFormLayout()
        form.addRow("下载目录", self._row_with_browse(self.download_edit))
        form.addRow("models 目录", self._row_with_browse(self.comfyui_edit, "选择 models 目录"))
        form.addRow("分享工作流目录", self._row_with_browse(self.share_edit))

        self.library_list = QListWidget()
        self._reload_library_list()

        lib_buttons = QHBoxLayout()
        btn_add = QPushButton("添加外部库…")
        btn_add.clicked.connect(self._add_library)
        btn_remove = QPushButton("从列表移除")
        btn_remove.clicked.connect(self._remove_library)
        lib_buttons.addWidget(btn_add)
        lib_buttons.addWidget(btn_remove)
        lib_buttons.addStretch(1)

        legacy = settings.external_models_dir.strip()
        legacy_text = ""
        if legacy and self._state.active_by_path(legacy) is None:
            legacy_text = f"设置里还有旧的外部目录 {legacy}。请用「添加外部库」重新选择并确定结构，程序不会猜测结构。"

        tip = QLabel("每条外部库添加时选定结构，确定后路径和结构不能再改。ComfyUI 自己的下载仍进内部 models。")
        tip.setWordWrap(True)
        self.legacy_label = QLabel(legacy_text)
        self.legacy_label.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(tip)
        if legacy_text:
            layout.addWidget(self.legacy_label)
        layout.addWidget(QLabel("外部模型库"))
        layout.addWidget(self.library_list, stretch=1)
        layout.addLayout(lib_buttons)
        layout.addWidget(buttons)

    def result_settings(self) -> AppSettings:
        legacy = self._settings.external_models_dir.strip()
        if legacy and self._state.active_by_path(legacy):
            legacy = ""
        return AppSettings(
            download_dir=self.download_edit.text().strip(),
            comfyui_dir=self.comfyui_edit.text().strip(),
            share_dir=self.share_edit.text().strip(),
            external_models_dir=legacy,
        )

    def result_logs(self) -> list[str]:
        return list(self._logs)

    def _row_with_browse(self, edit: QLineEdit, title: str = "选择目录"):
        row = QHBoxLayout()
        row.addWidget(edit, stretch=1)
        btn = QPushButton("浏览…")
        btn.clicked.connect(lambda: self._browse(edit, title))
        row.addWidget(btn)
        return row

    def _browse(self, edit: QLineEdit, title: str = "选择目录") -> None:
        start = edit.text().strip() or str(self._settings.comfyui_dir or "")
        path = QFileDialog.getExistingDirectory(self, title, start)
        if path:
            edit.setText(path)

    def _reload_library_list(self) -> None:
        self.library_list.clear()
        for item in self._state.libraries:
            text = f"{item.path}    {item.structure_label()}"
            row = QListWidgetItem(text)
            row.setData(Qt.ItemDataRole.UserRole, item.path)
            self.library_list.addItem(row)

    def _selected_library(self) -> LibraryRecord | None:
        row = self.library_list.currentRow()
        if row < 0 or row >= len(self._state.libraries):
            return None
        return self._state.libraries[row]

    def _add_library(self) -> None:
        start = self.comfyui_edit.text().strip()
        path = QFileDialog.getExistingDirectory(self, "选择外部模型库目录", start)
        if not path:
            return
        if self._state.active_by_path(path):
            QMessageBox.warning(self, "提示", "这个目录已经在列表里。")
            return
        structure, ok = _ask_structure(self)
        if not ok:
            return
        bound = self._state.binding_structure(path)
        if bound and bound != structure:
            QMessageBox.warning(
                self,
                "提示",
                f"这个目录以前确定过结构（{'官方' if bound == 'standard' else 'comfyHelp'}），不能改成另一种。",
            )
            return
        answer = QMessageBox.question(
            self,
            "确认结构",
            f"{path}\n结构：{'官方' if structure == 'standard' else 'comfyHelp'}\n\n"
            "一旦确定就无法修改。以后只能从列表移除记录，不能改这条的结构。是否写入？",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        record = LibraryRecord(
            path=path,
            structure=structure,
            initialized=0,
            yaml_id=self._state.next_yaml_id(),
        )
        self._state.libraries.append(record)
        self._state.remember_binding(path, structure)
        self._reload_library_list()
        self.library_list.setCurrentRow(len(self._state.libraries) - 1)

    def _remove_library(self) -> None:
        lib = self._selected_library()
        if lib is None:
            QMessageBox.information(self, "提示", "请先选中一条外部库。")
            return
        answer = QMessageBox.question(
            self,
            "移除外部库",
            f"只从列表移除 {lib.path}，不删除磁盘上的文件。是否继续？",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._state.libraries = [
            item for item in self._state.libraries if norm_dir(item.path) != norm_dir(lib.path)
        ]
        self._reload_library_list()

    def _on_accept(self) -> None:
        result = self.result_settings()
        if not result.is_complete():
            QMessageBox.warning(self, "提示", "请完整填写下载目录、models 目录和分享工作流目录。")
            return
        self._state.download_path = ""
        self._state.download_architecture = ""

        for item in self._state.libraries:
            if item.structure != "standard" or item.initialized:
                continue
            answer = QMessageBox.question(
                self,
                "建立官方目录结构",
                f"是否现在在 {item.path} 建立官方目录结构？\n选「否」只是推迟，第一次入库到这个库时仍会建立。",
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._logs.extend(ensure_standard_structure(item, self._catalog))
                item.initialized = 1
        save_local(self._state)
        self.accept()


def _ask_structure(parent: QDialog) -> tuple[str, bool]:
    box = QMessageBox(parent)
    box.setWindowTitle("选择结构")
    box.setText("这个外部库使用哪种目录结构？确定后不能修改。")
    btn_std = box.addButton("官方", QMessageBox.ButtonRole.AcceptRole)
    btn_help = box.addButton("comfyHelp", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
    box.exec()
    clicked = box.clickedButton()
    if clicked is btn_std:
        return "standard", True
    if clicked is btn_help:
        return "comfyHelp", True
    return "", False
