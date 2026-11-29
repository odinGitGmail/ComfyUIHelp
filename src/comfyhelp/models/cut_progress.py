"""剪切进度：每个文件一条进度条，剪切在后台线程进行。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .file_ops import cut_to_destination, move_existing_file
from .mapping import MapEntry


class CutWorker(QThread):
    started_one = Signal(int)
    finished_one = Signal(int, bool, str)
    all_done = Signal()

    def __init__(self, plans: list[dict], download: str) -> None:
        super().__init__()
        self._plans = plans
        self._download = download
        self.ok_entries: list[MapEntry] = []
        self.ok_originals: list[str] = []
        self.fails: list[str] = []

    def run(self) -> None:
        download = Path(self._download)
        for index, plan in enumerate(self._plans):
            self.started_one.emit(index)
            entry = MapEntry(
                type=plan["model_type"],
                original=plan["original"],
                renamed=plan["mapped"],
                location=plan["location"],
                disk_path=plan["disk_path"],
                library_path=plan["library_path"],
            )
            source = plan.get("source")
            if source:
                result = move_existing_file(Path(source), Path(plan["dest"]), Path(plan["root"]), entry)
            else:
                result = cut_to_destination(download, Path(plan["dest"]), Path(plan["root"]), entry)
            if result.ok:
                self.ok_entries.append(entry)
                self.ok_originals.append(str(plan.get("row_original") or plan["original"]))
                self.finished_one.emit(index, True, "")
            else:
                self.fails.append(f"{plan['original']}: {result.message}")
                self.finished_one.emit(index, False, result.message)
        self.all_done.emit()


class CutProgressDialog(QDialog):
    """每个待剪切文件一条进度条。条下两行居中：原名，以及 序号/总数。"""

    def __init__(self, names: list[str], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("正在剪切")
        self.resize(560, 480)
        self._bars: list[QProgressBar] = []
        total = len(names)

        host = QWidget()
        rows = QVBoxLayout(host)
        rows.setContentsMargins(8, 8, 8, 8)
        for index, name in enumerate(names, start=1):
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setTextVisible(False)
            name_label = QLabel(name)
            name_label.setWordWrap(True)
            name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            count_label = QLabel(f"{index}/{total}")
            count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            rows.addWidget(bar)
            rows.addWidget(name_label)
            rows.addWidget(count_label)
            self._bars.append(bar)
        rows.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(host)

        self._close = QPushButton("关闭")
        self._close.setEnabled(False)
        self._close.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addWidget(scroll, stretch=1)
        layout.addWidget(self._close)

    def mark_started(self, index: int) -> None:
        bar = self._bars[index]
        bar.setRange(0, 0)

    def mark_finished(self, index: int, ok: bool, _message: str) -> None:
        bar = self._bars[index]
        bar.setRange(0, 100)
        bar.setValue(100 if ok else 0)

    def mark_done(self) -> None:
        self._close.setEnabled(True)
        self.setWindowTitle("剪切结束")
