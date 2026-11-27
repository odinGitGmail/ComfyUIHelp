"""设置对话框。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from .config import AppSettings


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setMinimumWidth(560)
        self._settings = settings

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
        buttons.accepted.connect(self.accept)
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
