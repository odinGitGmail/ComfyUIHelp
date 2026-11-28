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
        self._hits: dict[str, list[DownloadHit]] = {}

        tip = QLabel(
            "上边是缺少的模型。点其中一项：右边是本地相近文件，勾选后点「匹配模型」写回工作流；"
            "下边只显示这一项的公开直链，双击打开。"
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
        self.right_hint = QLabel("")
        self.right_hint.setWordWrap(True)
        right_layout.addWidget(self.right_hint)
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
        layout.addWidget(QLabel("当前这项的公开直链（双击用系统浏览器打开）"))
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
        if item.candidates:
            self.right_hint.setText("勾选一个本地文件，再点「匹配模型」写回工作流。")
        else:
            self.right_hint.setText("本地没有相近文件，所以这里是空的。用下边这一项的直链下载。")
        self._show_links_for_row(row)

    def _show_links_for_row(self, row: int) -> None:
        self.link_list.clear()
        if row < 0 or row >= len(self._items):
            return
        name = self._items[row].ref.name
        if name not in self._hits:
            return
        hits = self._hits[name]
        if not hits:
            it = QListWidgetItem("这一项没有公开直链")
            it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.link_list.addItem(it)
            return
        for hit in hits:
            label = f"[{hit.site}] {hit.title}"
            if hit.downloads is not None:
                label += f"  ·  近30天 {hit.downloads}"
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, hit.url)
            self.link_list.addItem(it)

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
        self._hits = {name: list(hits) for name, hits in results}
        total = sum(len(hits) for hits in self._hits.values())
        self._show_links_for_row(self.left.currentRow())
        self.status.setText(f"检索完成：公开直链 {total} 条。点上边某一项，下边只显示这一项。")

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
