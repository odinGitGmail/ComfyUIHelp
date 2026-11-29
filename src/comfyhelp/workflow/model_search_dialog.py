"""按完整文件名检索模型公开直链。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
)

from .download_search import DownloadHit, search_all_public_direct_links
from ..common.i18n import t


class _SearchWorker(QThread):
    progress = Signal(str)
    finished_ok = Signal(list)
    finished_err = Signal(str)

    def __init__(self, filename: str) -> None:
        super().__init__()
        self._filename = filename

    def run(self) -> None:
        try:
            hits = search_all_public_direct_links(
                self._filename,
                progress=lambda m: self.progress.emit(m),
            )
            self.finished_ok.emit(hits)
        except Exception as exc:  # noqa: BLE001
            self.finished_err.emit(str(exc))


class ModelSearchDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("模型搜索下载"))
        self.resize(720, 480)
        self._worker: _SearchWorker | None = None

        tip = QLabel(
            "输入模型完整文件名（含扩展名，严格匹配）。"
            "检索免登录公开直链。双击或右键可复制下载链接；右键也可在浏览器中打开。"
        )
        tip.setWordWrap(True)

        row = QHBoxLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如 z_image_turbo_bf16.safetensors")
        self.name_edit.returnPressed.connect(self.start_search)
        self.search_btn = QPushButton("搜索")
        self.search_btn.clicked.connect(self.start_search)
        row.addWidget(self.name_edit, stretch=1)
        row.addWidget(self.search_btn)

        self.result_list = QListWidget()
        self.result_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.result_list.customContextMenuRequested.connect(self._on_result_menu)
        self.result_list.itemActivated.connect(self._copy_item)

        self.status = QLabel("")
        self.status.setWordWrap(True)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(tip)
        layout.addLayout(row)
        layout.addWidget(self.result_list, stretch=1)
        layout.addWidget(self.status)
        layout.addWidget(buttons)

    def start_search(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            self.status.setText("请输入模型完整文件名。")
            return
        if self._worker and self._worker.isRunning():
            self.status.setText("正在检索，请稍候。")
            return
        self.result_list.clear()
        self.search_btn.setEnabled(False)
        self.status.setText(f"正在检索：{name}")
        self._worker = _SearchWorker(name)
        self._worker.progress.connect(self.status.setText)
        self._worker.finished_ok.connect(self._on_ok)
        self._worker.finished_err.connect(self._on_err)
        self._worker.start()

    def _on_ok(self, hits: list) -> None:
        self.search_btn.setEnabled(True)
        if not hits:
            item = QListWidgetItem("无公开直链")
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.result_list.addItem(item)
            self.status.setText("检索完成：无公开直链")
            return
        for hit in hits:
            if not isinstance(hit, DownloadHit):
                continue
            text = f"[{hit.site}] {hit.title}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, hit.url)
            self.result_list.addItem(item)
        self.status.setText(f"检索完成：公开直链 {self.result_list.count()} 条（双击复制链接）")

    def _on_err(self, message: str) -> None:
        self.search_btn.setEnabled(True)
        self.status.setText(f"检索失败：{message}")

    def _url_of(self, item: QListWidgetItem | None) -> str:
        if item is None:
            return ""
        url = item.data(Qt.ItemDataRole.UserRole)
        return str(url) if url else ""

    def _copy_url(self, url: str) -> None:
        if not url:
            return
        QGuiApplication.clipboard().setText(url)
        self.status.setText(f"已复制：{url}")

    def _copy_item(self, item: QListWidgetItem) -> None:
        self._copy_url(self._url_of(item))

    def _open_url(self, url: str) -> None:
        if not url:
            return
        QDesktopServices.openUrl(QUrl(url))

    def _on_result_menu(self, pos) -> None:
        item = self.result_list.itemAt(pos)
        url = self._url_of(item)
        if not url:
            return
        menu = QMenu(self)
        act_copy = QAction("复制下载链接", self)
        act_copy.triggered.connect(lambda: self._copy_url(url))
        act_open = QAction("用浏览器打开", self)
        act_open.triggered.connect(lambda: self._open_url(url))
        menu.addAction(act_copy)
        menu.addAction(act_open)
        menu.exec(self.result_list.mapToGlobal(pos))
