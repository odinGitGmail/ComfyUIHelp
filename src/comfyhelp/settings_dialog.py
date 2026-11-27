"""设置对话框。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from .config import AppSettings


class SettingsDialog(QDialog):
    def __init__(
        self,
        settings: AppSettings,
        parent=None,
        *,
        first_run: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("首次运行设置" if first_run else "设置")
        self.setMinimumWidth(560)
        self._settings = settings
        self._first_run = first_run

        self.download_edit = QLineEdit(settings.download_dir)
        self.comfyui_edit = QLineEdit(settings.comfyui_dir)
        self.share_edit = QLineEdit(settings.share_dir)

        form = QFormLayout()
        form.addRow("下载目录", self._row_with_browse(self.download_edit))
        form.addRow("ComfyUI 目录", self._row_with_browse(self.comfyui_edit))
        form.addRow("分享工作流目录", self._row_with_browse(self.share_edit))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _row_with_browse(self, edit: QLineEdit):
        row = QHBoxLayout()
        row.addWidget(edit, stretch=1)
        btn = QPushButton("浏览…")
        btn.clicked.connect(lambda: self._browse(edit))
        row.addWidget(btn)
        return row

    def _browse(self, edit: QLineEdit) -> None:
        start = edit.text().strip() or str(self._settings.comfyui_dir or "")
        path = QFileDialog.getExistingDirectory(self, "选择目录", start)
        if path:
            edit.setText(path)

    def result_settings(self) -> AppSettings:
        return AppSettings(
            download_dir=self.download_edit.text().strip(),
            comfyui_dir=self.comfyui_edit.text().strip(),
            share_dir=self.share_edit.text().strip(),
        )

    def _on_accept(self) -> None:
        result = self.result_settings()
        if not result.is_complete():
            QMessageBox.warning(self, "提示", "请完整填写下载目录、ComfyUI 目录和分享工作流目录。")
            return
        self.accept()
