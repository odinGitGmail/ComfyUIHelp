"""主窗口。"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from .config import list_model_types, load_settings, save_settings, settings_file_exists
from .file_ops import cut_rename_all, open_in_file_manager
from .mapping import MapEntry, load_mapping, save_mapping, upsert_entries
from .paths import workflows_dir
from .rename_table import RenameTable, RowItem
from .settings_dialog import SettingsDialog
from .workflow import load_workflow, make_share_filename, restore_original_names, save_workflow


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ComfyUIHelp")
        self.resize(960, 640)

        self.settings = load_settings()
        self._type_rows: dict[str, list[RowItem]] = {}
        self._current_type: str = ""
        self._loaded_workflow_path: Path | None = None
        self._loaded_workflow_data = None

        self._build_menu()
        self._build_ui()
        self._reload_types()
        self._update_status()

    def ensure_settings_ready(self) -> bool:
        """
        若尚无 settings.json，强制弹出设置；取消则返回 False（应退出程序）。
        确定并写文件后返回 True。
        """
        if settings_file_exists():
            self.settings = load_settings()
            self._reload_types()
            self._update_status()
            return True

        QMessageBox.information(
            self,
            "首次运行",
            "未找到 settings.json，请先完成目录设置。\n设置将保存在工具根目录。",
        )
        dlg = SettingsDialog(self.settings, self, first_run=True)
        if not dlg.exec():
            return False
        self.settings = dlg.result_settings()
        save_settings(self.settings)
        self._reload_types()
        self._update_status()
        return True

    def _build_menu(self) -> None:
        menu = self.menuBar()

        file_menu = menu.addMenu("文件")
        act_rename = QAction("改名入库", self)
        act_rename.triggered.connect(self.show_rename_page)
        file_menu.addAction(act_rename)
        file_menu.addSeparator()
        act_settings = QAction("设置…", self)
        act_settings.triggered.connect(self.open_settings)
        file_menu.addAction(act_settings)

        share_menu = menu.addMenu("分享")
        act_pick = QAction("选择分享工作流…", self)
        act_pick.triggered.connect(self.pick_workflow)
        share_menu.addAction(act_pick)

        help_menu = menu.addMenu("帮助")
        act_about = QAction("关于", self)
        act_about.triggered.connect(self._about)
        help_menu.addAction(act_about)

    def _build_ui(self) -> None:
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_rename_page())  # 0
        self.stack.addWidget(self._build_share_page())  # 1
        self.setCentralWidget(self.stack)
        self.setStatusBar(QStatusBar())

    def _build_rename_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        top = QHBoxLayout()
        top.addWidget(QLabel("模型类型："))
        self.type_combo = QComboBox()
        self.type_combo.currentTextChanged.connect(self._on_type_changed)
        top.addWidget(self.type_combo, stretch=1)

        btn_refresh = QPushButton("刷新类型")
        btn_refresh.clicked.connect(self._reload_types)
        top.addWidget(btn_refresh)

        btn_settings = QPushButton("设置")
        btn_settings.clicked.connect(self.open_settings)
        top.addWidget(btn_settings)
        layout.addLayout(top)

        hint = QLabel(
            "将文件拖入下表（只读取文件名）。修改名可写成 xxx/xxx/name.safetensors；"
            "确定后会从下载目录按原名查找并剪切到对应 models 子目录。"
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.table = RenameTable()
        layout.addWidget(self.table, stretch=1)

        actions = QHBoxLayout()
        btn_remove = QPushButton("删除选中行")
        btn_remove.clicked.connect(self.table.remove_selected)
        actions.addWidget(btn_remove)

        btn_clear = QPushButton("清空当前类型")
        btn_clear.clicked.connect(self._clear_current_type)
        actions.addWidget(btn_clear)
        actions.addStretch(1)

        self.confirm_btn = QPushButton("确定（全部类型剪切改名）")
        self.confirm_btn.clicked.connect(self.confirm_all)
        actions.addWidget(self.confirm_btn)
        layout.addLayout(actions)
        return page

    def _build_share_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        header = QHBoxLayout()
        self.workflow_path_label = QLabel("未加载工作流")
        self.workflow_path_label.setWordWrap(True)
        header.addWidget(self.workflow_path_label, stretch=1)

        btn_repick = QPushButton("重新选择…")
        btn_repick.clicked.connect(self.pick_workflow)
        header.addWidget(btn_repick)
        layout.addLayout(header)

        tip = QLabel("下方为已加载的工作流内容（只读）。点击「分享」将按映射还原原名并另存。")
        tip.setWordWrap(True)
        layout.addWidget(tip)

        self.workflow_view = QPlainTextEdit()
        self.workflow_view.setReadOnly(True)
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(10)
        self.workflow_view.setFont(font)
        layout.addWidget(self.workflow_view, stretch=1)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.share_btn = QPushButton("分享")
        self.share_btn.setMinimumWidth(140)
        self.share_btn.setEnabled(False)
        self.share_btn.clicked.connect(self.share_workflow)
        bottom.addWidget(self.share_btn)
        layout.addLayout(bottom)
        return page

    def show_rename_page(self) -> None:
        self.stack.setCurrentIndex(0)
        self._update_status()

    def show_share_page(self) -> None:
        self.stack.setCurrentIndex(1)

    def _about(self) -> None:
        QMessageBox.information(
            self,
            "关于",
            "ComfyUIHelp 0.1.5\nComfyUI 模型改名映射与工作流分享工具",
        )

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            self.settings = dlg.result_settings()
            save_settings(self.settings)
            self._reload_types()
            self._update_status()


    def _reload_types(self) -> None:
        self._persist_current_type()
        current = self.type_combo.currentText()
        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        types = list_model_types(self.settings.comfyui_dir) if self.settings.comfyui_dir else []
        if types:
            self.type_combo.addItems(types)
        self.type_combo.blockSignals(False)

        if types:
            if current in types:
                self.type_combo.setCurrentText(current)
            self._current_type = self.type_combo.currentText()
            self._load_type_into_table(self._current_type)
        else:
            self._current_type = ""
            self.table.clear_rows()
            if not self.settings.comfyui_dir:
                self.statusBar().showMessage("请先在设置中配置 ComfyUI 目录")
            else:
                self.statusBar().showMessage("未找到 models 子目录，请检查 ComfyUI 目录")

    def _persist_current_type(self) -> None:
        if not self._current_type:
            return
        self._type_rows[self._current_type] = self.table.collect_rows()

    def _load_type_into_table(self, typ: str) -> None:
        rows = self._type_rows.get(typ, [])
        self.table.load_rows(rows)

    def _on_type_changed(self, typ: str) -> None:
        if not typ:
            return
        self._persist_current_type()
        self._current_type = typ
        self._load_type_into_table(typ)

    def _clear_current_type(self) -> None:
        self.table.clear_rows()
        if self._current_type:
            self._type_rows[self._current_type] = []

    def _collect_all_entries(self) -> list[MapEntry]:
        self._persist_current_type()
        entries: list[MapEntry] = []
        for typ, rows in self._type_rows.items():
            for row in rows:
                entries.append(
                    MapEntry(type=typ, original=row.original, renamed=row.renamed)
                )
        return entries

    def confirm_all(self) -> None:
        if not self.settings.download_dir:
            QMessageBox.warning(self, "提示", "请先设置下载目录")
            return
        if not self.settings.comfyui_dir:
            QMessageBox.warning(self, "提示", "请先设置 ComfyUI 目录")
            return

        entries = self._collect_all_entries()
        if not entries:
            QMessageBox.information(self, "提示", "没有任何改名条目")
            return

        reply = QMessageBox.question(
            self,
            "确认",
            f"将对 {len(entries)} 个文件执行剪切改名，并更新映射。是否继续？",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        results = cut_rename_all(
            self.settings.download_dir,
            self.settings.comfyui_dir,
            entries,
        )
        ok_entries = [r.entry for r in results if r.ok]
        fail_msgs = [
            f"{r.entry.type}/{r.entry.original}: {r.message}" for r in results if not r.ok
        ]

        if ok_entries:
            merged = upsert_entries(load_mapping(), ok_entries)
            save_mapping(merged)
            ok_keys = {(e.type, e.original) for e in ok_entries}
            for typ in list(self._type_rows.keys()):
                self._type_rows[typ] = [
                    r for r in self._type_rows[typ] if (typ, r.original) not in ok_keys
                ]
            if self._current_type:
                self._load_type_into_table(self._current_type)

        if fail_msgs:
            QMessageBox.warning(
                self,
                "部分失败",
                f"成功 {len(ok_entries)} 个，失败 {len(fail_msgs)} 个：\n"
                + "\n".join(fail_msgs[:20]),
            )
        else:
            QMessageBox.information(self, "完成", f"已成功处理 {len(ok_entries)} 个文件")
        self._update_status()

    def pick_workflow(self) -> None:
        if not self.settings.comfyui_dir:
            QMessageBox.warning(self, "提示", "请先设置 ComfyUI 目录")
            return
        start = workflows_dir(self.settings.comfyui_dir)
        start.mkdir(parents=True, exist_ok=True)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择要分享的工作流",
            str(start),
            "JSON 工作流 (*.json);;所有文件 (*.*)",
        )
        if not path:
            return
        try:
            data = load_workflow(path)
            text = json.dumps(data, ensure_ascii=False, indent=2)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "错误", f"无法读取工作流：{exc}")
            return

        self._loaded_workflow_path = Path(path)
        self._loaded_workflow_data = data
        self.workflow_path_label.setText(f"已加载：{path}")
        self.workflow_view.setPlainText(text)
        self.share_btn.setEnabled(True)
        self.show_share_page()
        self.statusBar().showMessage("工作流已加载，点击下方「分享」即可转换另存")

    def share_workflow(self) -> None:
        if not self.settings.share_dir:
            QMessageBox.warning(self, "提示", "请先设置分享工作流目录")
            return
        if self._loaded_workflow_data is None or self._loaded_workflow_path is None:
            QMessageBox.warning(self, "提示", "请先通过「分享 → 选择分享工作流」加载文件")
            return

        entries = load_mapping()
        restored, count = restore_original_names(self._loaded_workflow_data, entries)
        out_name = make_share_filename(self._loaded_workflow_path)
        out_path = Path(self.settings.share_dir) / out_name
        if out_path.exists():
            stem = out_path.stem
            suffix = out_path.suffix
            i = 2
            while True:
                candidate = out_path.with_name(f"{stem}_{i}{suffix}")
                if not candidate.exists():
                    out_path = candidate
                    break
                i += 1

        try:
            save_workflow(restored, out_path)
        except OSError as exc:
            QMessageBox.critical(self, "错误", f"保存失败：{exc}")
            return

        open_in_file_manager(out_path.parent)
        QMessageBox.information(
            self,
            "分享完成",
            f"已另存：{out_path}\n还原替换次数：{count}\n原工作流未修改。",
        )

    def _update_status(self) -> None:
        parts = [
            f"下载: {self.settings.download_dir or '未设置'}",
            f"ComfyUI: {self.settings.comfyui_dir or '未设置'}",
            f"分享: {self.settings.share_dir or '未设置'}",
            f"映射条目: {len(load_mapping())}",
        ]
        self.statusBar().showMessage(" | ".join(parts))
