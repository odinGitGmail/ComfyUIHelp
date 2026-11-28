"""检查缺少模型：左右候选勾选、匹配写回、公开直链检索。"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .download_search import DownloadHit, search_all_public_direct_links
from .model_match import MissingModelItem


@dataclass
class RowWidgets:
    item: MissingModelItem
    left_item: QListWidgetItem
    right_list: QListWidget


class _SearchWorker(QThread):
    progress = Signal(str)
    finished_ok = Signal(list)
    finished_err = Signal(str)

    def __init__(self, filenames: list[str]) -> None:
        super().__init__()
        self._filenames = filenames

    def run(self) -> None:
        try:
            results: list[tuple[str, list[DownloadHit]]] = []
            for name in self._filenames:
                self.progress.emit(f"检索：{name}")
                hits = search_all_public_direct_links(
                    name, progress=lambda m: self.progress.emit(m)
                )
                results.append((name, hits))
            self.finished_ok.emit(results)
        except Exception as exc:  # noqa: BLE001
            self.finished_err.emit(str(exc))


class MissingModelsDialog(QDialog):
    """
    左：工作流模型名；右：当前选中项的本地模糊候选（可勾选，单选）。
    """

    def __init__(
        self,
        items: list[MissingModelItem],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("检查缺少模型")
        self.resize(960, 560)
        self._items = items
        self._rows: list[RowWidgets] = []
        self._worker: _SearchWorker | None = None
        self._replacements: dict[str, str] = {}

        tip = QLabel(
            "左侧为工作流中缺少的模型；选中一行后在右侧勾选本地候选（每行仅一个）。"
            "「匹配模型」只写回已勾选项。未勾选/无候选将检索免登录公开直链。"
        )
        tip.setWordWrap(True)

        self.left = QListWidget()
        self.left.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.left.customContextMenuRequested.connect(self._on_left_context_menu)
        self.left.currentRowChanged.connect(self._on_left_changed)

        self.right = QListWidget()
        self.right.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.right.itemChanged.connect(self._on_right_item_changed)

        splitter = QSplitter()
        left_box = QWidget()
        left_layout = QVBoxLayout(left_box)
        left_layout.addWidget(QLabel("工作流模型"))
        left_layout.addWidget(self.left)
        right_box = QWidget()
        right_layout = QVBoxLayout(right_box)
        right_layout.addWidget(QLabel("本地候选（勾选 = 用此文件名替换）"))
        right_layout.addWidget(self.right)
        splitter.addWidget(left_box)
        splitter.addWidget(right_box)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)

        self.link_list = QListWidget()
        self.link_list.itemActivated.connect(self._open_link_item)
        self.status = QLabel("")
        self.status.setWordWrap(True)

        btn_row = QHBoxLayout()
        self.btn_search = QPushButton("检索公开直链")
        self.btn_search.clicked.connect(self.start_search)
        self.btn_apply = QPushButton("匹配模型")
        self.btn_apply.clicked.connect(self._apply)
        btn_row.addWidget(self.btn_search)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_apply)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(tip)
        layout.addWidget(splitter, stretch=3)
        layout.addWidget(QLabel("公开直链（双击用系统浏览器打开）"))
        layout.addWidget(self.link_list, stretch=1)
        layout.addWidget(self.status)
        layout.addLayout(btn_row)
        layout.addWidget(buttons)

        self._populate()

    def replacements(self) -> dict[str, str]:
        return dict(self._replacements)

    def _populate(self) -> None:
        self.left.clear()
        self._rows.clear()
        for item in self._items:
            text = f"[{item.ref.model_type}] {item.ref.name}"
            if not item.candidates:
                text += "  （无本地候选）"
            lw = QListWidgetItem(text)
            lw.setData(Qt.ItemDataRole.UserRole, item)
            self.left.addItem(lw)
            self._rows.append(RowWidgets(item=item, left_item=lw, right_list=self.right))
        if self._items:
            self.left.setCurrentRow(0)

    def _on_left_context_menu(self, pos) -> None:
        item = self.left.itemAt(pos)
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if data is None:
            return
        name = data.ref.name
        menu = QMenu(self)
        act = QAction("复制模型完整名称", self)
        act.triggered.connect(lambda: self._copy_model_name(name))
        menu.addAction(act)
        menu.exec(self.left.mapToGlobal(pos))

    def _copy_model_name(self, name: str) -> None:
        QGuiApplication.clipboard().setText(name)
        self.status.setText(f"已复制：{name}")

    def _on_left_changed(self, row: int) -> None:
        self.right.blockSignals(True)
        self.right.clear()
        if row < 0 or row >= len(self._items):
            self.right.blockSignals(False)
            return
        item = self._items[row]
        for cand in item.candidates:
            it = QListWidgetItem(cand.label)
            it.setData(Qt.ItemDataRole.UserRole, cand.relative)
            it.setFlags(
                it.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
            )
            checked = item.selected == cand.relative
            it.setCheckState(
                Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            )
            self.right.addItem(it)
        self.right.blockSignals(False)

    def _on_right_item_changed(self, changed: QListWidgetItem) -> None:
        row = self.left.currentRow()
        if row < 0 or row >= len(self._items):
            return
        item = self._items[row]
        # 单选：勾一个就清其它
        self.right.blockSignals(True)
        if changed.checkState() == Qt.CheckState.Checked:
            for i in range(self.right.count()):
                it = self.right.item(i)
                if it is not changed:
                    it.setCheckState(Qt.CheckState.Unchecked)
            item.selected = str(changed.data(Qt.ItemDataRole.UserRole) or "")
        else:
            current = str(changed.data(Qt.ItemDataRole.UserRole) or "")
            if item.selected == current:
                item.selected = None
        self.right.blockSignals(False)

    def _collect_need_search(self) -> list[str]:
        names: list[str] = []
        for item in self._items:
            if item.selected:
                continue
            names.append(item.ref.name)
        return names

    def start_search(self) -> None:
        names = self._collect_need_search()
        if not names:
            QMessageBox.information(self, "提示", "没有需要检索的项（均已勾选或列表为空）。")
            return
        if self._worker and self._worker.isRunning():
            QMessageBox.information(self, "提示", "正在检索，请稍候。")
            return
        self.link_list.clear()
        self.btn_search.setEnabled(False)
        self.status.setText("开始检索…")
        self._worker = _SearchWorker(names)
        self._worker.progress.connect(self.status.setText)
        self._worker.finished_ok.connect(self._on_search_ok)
        self._worker.finished_err.connect(self._on_search_err)
        self._worker.start()

    def _on_search_ok(self, results: list) -> None:
        self.btn_search.setEnabled(True)
        total = 0
        for name, hits in results:
            if not hits:
                it = QListWidgetItem(f"{name}  →  无公开直链")
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                self.link_list.addItem(it)
                continue
            for hit in hits:
                total += 1
                label = f"[{hit.site}] {name}  |  {hit.title}"
                it = QListWidgetItem(label)
                it.setData(Qt.ItemDataRole.UserRole, hit.url)
                self.link_list.addItem(it)
        self.status.setText(f"检索完成：公开直链 {total} 条（双击打开）")

    def _on_search_err(self, message: str) -> None:
        self.btn_search.setEnabled(True)
        self.status.setText(f"检索失败：{message}")

    def _open_link_item(self, item: QListWidgetItem) -> None:
        url = item.data(Qt.ItemDataRole.UserRole)
        if not url:
            return
        QDesktopServices.openUrl(QUrl(str(url)))

    def _apply(self) -> None:
        reps: dict[str, str] = {}
        for item in self._items:
            if item.selected:
                reps[item.ref.name] = item.selected
        if not reps:
            QMessageBox.warning(self, "提示", "请先在右侧勾选要替换的本地模型。")
            return
        self._replacements = reps
        self.accept()
