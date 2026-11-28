"""主窗口。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from PySide6.QtGui import QAction, QCloseEvent, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from .comfyui_update import CheckWorker, UpdateCheck, UpdateWorker, install_still_running
from .config import load_settings, save_settings, settings_file_exists
from . import __version__
from .cut_conflict_dialog import ConflictRow, CutConflictDialog
from .extension_dialog import ExtensionDialog
from .file_ops import cut_to_destination, move_existing_file, open_in_file_manager
from .folder_catalog import FolderCatalog
from .install_paths import parse_comfyhelp_rename, parse_internal_rename, parse_standard_rename
from .library_layout import (
    catalog_from_state,
    ensure_architecture_structure,
    ensure_standard_structure,
    sync_libraries,
    write_extra_model_paths,
)
from .local_store import LibraryRecord, load_local, save_local
from .mapping import MapEntry, load_mapping, save_mapping, upsert_entries
from .mapping_editor_dialog import MappingEditorDialog
from .missing_models_dialog import MissingModelsDialog
from .model_match import build_missing_items
from .model_refs import extract_model_refs
from .model_replace import apply_model_replacements
from .model_search_dialog import ModelSearchDialog
from .paths import models_dir, tool_root, workflows_dir
from .rename_table import RenameTable, RowItem
from .settings_dialog import SettingsDialog
from .workflow import load_workflow, make_share_filename, restore_original_names, save_workflow


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ComfyUIHelp")
        self.resize(960, 640)

        self.settings = load_settings()
        self.local = load_local()
        self.catalog = FolderCatalog()
        self._page_mode = "rename"
        self._row_buckets: dict[str, dict[str, list[RowItem]]] = {"rename": {}, "migrate": {}}
        self._path_errors: dict[str, set[str]] = {}
        self._current_type: str = ""
        self._loaded_workflow_path: Path | None = None
        self._loaded_workflow_data = None
        self._cut_library: LibraryRecord | None = None
        self._comfy_check: CheckWorker | None = None
        self._comfy_update: UpdateWorker | None = None
        self._comfy_check_manual = False
        self._closing = False

        self._build_menu()
        self._build_ui()
        self._apply_runtime_logs(sync_libraries(self.settings.comfyui_dir, self.local))
        self.catalog = catalog_from_state(self.local)
        self._reload_types()
        self._reload_destinations()
        self._update_status()

    def ensure_settings_ready(self) -> bool:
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
        dlg = SettingsDialog(self.settings, self, first_run=True, catalog=self.catalog)
        if not dlg.exec():
            return False
        self.settings = dlg.result_settings()
        save_settings(self.settings)
        for line in dlg.result_logs():
            self.log(line)
        self.local = load_local()
        self._apply_runtime_logs(sync_libraries(self.settings.comfyui_dir, self.local))
        self.catalog = catalog_from_state(self.local)
        self._reload_types()
        self._reload_destinations()
        self._update_status()
        return True

    def _build_menu(self) -> None:
        menu = self.menuBar()

        file_menu = menu.addMenu("文件")
        act_rename = QAction("改名入库", self)
        act_rename.triggered.connect(self.show_rename_page)
        file_menu.addAction(act_rename)

        act_migrate = QAction("内部模型移到外部", self)
        act_migrate.triggered.connect(self.show_migrate_page)
        file_menu.addAction(act_migrate)

        open_menu = file_menu.addMenu("打开")
        act_open_wf = QAction("工作流…", self)
        act_open_wf.triggered.connect(self.open_workflow_from_exe_dir)
        open_menu.addAction(act_open_wf)

        act_map = QAction("修改映射…", self)
        act_map.triggered.connect(self.open_mapping_editor)
        file_menu.addAction(act_map)

        act_search = QAction("模型搜索下载…", self)
        act_search.triggered.connect(self.open_model_search)
        file_menu.addAction(act_search)

        act_ext = QAction("扩展管理…", self)
        act_ext.triggered.connect(self.open_extension_manager)
        file_menu.addAction(act_ext)

        self._act_comfy_update = QAction("检查 ComfyUI 更新", self)
        self._act_comfy_update.triggered.connect(lambda: self.start_comfyui_update_check(True))
        file_menu.addAction(self._act_comfy_update)

        file_menu.addSeparator()
        act_settings = QAction("设置…", self)
        act_settings.triggered.connect(self.open_settings)
        file_menu.addAction(act_settings)

        share_menu = menu.addMenu("分享")
        act_pick = QAction("选择分享工作流…", self)
        act_pick.triggered.connect(self.pick_workflow_for_share)
        share_menu.addAction(act_pick)

        help_menu = menu.addMenu("帮助")
        act_about = QAction("关于", self)
        act_about.triggered.connect(self._about)
        help_menu.addAction(act_about)

    def _build_ui(self) -> None:
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_rename_page())  # 0
        self.stack.addWidget(self._build_workflow_page())  # 1

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setPlaceholderText("复杂操作会记在这里")
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(9)
        self.log_view.setFont(font)

        log_wrap = QWidget()
        log_layout = QVBoxLayout(log_wrap)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_layout.addWidget(QLabel("操作日志"))
        log_layout.addWidget(self.log_view, stretch=1)
        log_wrap.setMinimumWidth(260)
        log_wrap.setMaximumWidth(380)

        splitter = QSplitter()
        splitter.addWidget(self.stack)
        splitter.addWidget(log_wrap)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        self.setCentralWidget(splitter)
        self.setStatusBar(QStatusBar())

    def start_comfyui_update_check(self, manual: bool) -> None:
        if self._comfy_update is not None and self._comfy_update.isRunning():
            if manual:
                QMessageBox.information(self, "检查 ComfyUI 更新", "正在更新，请稍候。")
            return
        if self._comfy_check is not None and self._comfy_check.isRunning():
            if manual:
                self._comfy_check_manual = True
            return
        self._comfy_check_manual = manual
        if manual:
            self.log("正在检查 ComfyUI 稳定版…")
        self._comfy_check = CheckWorker()
        self._comfy_check.done.connect(self._comfy_check_done)
        self._comfy_check.start()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        for worker in (self._comfy_check, self._comfy_update):
            if worker is not None and worker.isRunning():
                worker.wait(1500)
        super().closeEvent(event)

    def _comfy_check_done(self, result: object) -> None:
        if self._closing or not isinstance(result, UpdateCheck):
            return
        manual = self._comfy_check_manual
        if result.error:
            self.log(result.error)
            if manual:
                QMessageBox.warning(self, "检查 ComfyUI 更新", result.error)
            return
        self._remember_comfy_check(result)
        if not result.update_available:
            text = f"ComfyUI 已是最新稳定版 {result.local_version or result.remote_version}"
            self.log(text)
            if manual:
                QMessageBox.information(self, "检查 ComfyUI 更新", text)
            return
        skipped = self.local.comfy_update.skipped_version == result.remote_version
        if skipped and not manual:
            self.log(f"已跳过 ComfyUI 稳定版 {result.remote_version}")
            return
        self._ask_comfy_update(result)

    def _remember_comfy_check(self, result: UpdateCheck, skipped: str | None = None) -> None:
        info = self.local.comfy_update
        info.install_dir = result.install_dir
        info.local_version = result.local_version
        info.local_commit = result.local_commit
        info.remote_version = result.remote_version
        info.remote_commit = result.remote_commit
        info.checked_at = datetime.now().isoformat(timespec="seconds")
        if skipped is not None:
            info.skipped_version = skipped
        save_local(self.local)

    def _ask_comfy_update(self, result: UpdateCheck) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("检查 ComfyUI 更新")
        box.setIcon(QMessageBox.Icon.Information)
        current = result.local_version or "未知"
        box.setText(f"发现新的稳定版 {result.remote_version}，当前是 {current}。是否更新？")
        yes = box.addButton("是", QMessageBox.ButtonRole.YesRole)
        box.addButton("否", QMessageBox.ButtonRole.NoRole)
        skip = box.addButton("跳过版本", QMessageBox.ButtonRole.ActionRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is yes:
            self._update_after_closed(result)
            return
        if clicked is skip:
            self._remember_comfy_check(result, skipped=result.remote_version)
            self.log(f"已跳过 ComfyUI 稳定版 {result.remote_version}")
            return
        self.log("本次不更新 ComfyUI")

    def _update_after_closed(self, result: UpdateCheck) -> None:
        root = Path(result.install_dir)
        if install_still_running(root):
            box = QMessageBox(self)
            box.setWindowTitle("检查 ComfyUI 更新")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText("Comfy Desktop 仍在运行，请先关闭。\n点「是」表示已经关闭，点「否」则本次不更新。")
            yes = box.addButton("是", QMessageBox.ButtonRole.YesRole)
            box.addButton("否", QMessageBox.ButtonRole.NoRole)
            box.exec()
            if box.clickedButton() is not yes:
                self.log("本次不更新 ComfyUI")
                return
            if install_still_running(root):
                QMessageBox.warning(self, "检查 ComfyUI 更新", "Comfy Desktop 或这份安装里的 Python 仍在运行，本次不更新。")
                self.log("Comfy Desktop 仍在运行，已取消更新")
                return
        self._start_comfy_update(result)

    def _start_comfy_update(self, result: UpdateCheck) -> None:
        self._act_comfy_update.setEnabled(False)
        self.log(f"开始更新 ComfyUI 到 {result.remote_version}")
        self._comfy_update = UpdateWorker(result.install_dir, result.remote_version, result.remote_commit)
        self._comfy_update.progress.connect(self.log)
        self._comfy_update.done.connect(lambda ok, message, check=result: self._comfy_update_done(ok, message, check))
        self._comfy_update.start()

    def _comfy_update_done(self, ok: bool, message: str, result: UpdateCheck) -> None:
        self._act_comfy_update.setEnabled(True)
        if self._closing:
            return
        self.log(message)
        if ok:
            result.local_version = result.remote_version
            result.local_commit = result.remote_commit
            skipped = "" if self.local.comfy_update.skipped_version == result.remote_version else None
            self._remember_comfy_check(result, skipped=skipped)
            QMessageBox.information(self, "检查 ComfyUI 更新", message)
            return
        if message.startswith("代码已切换到"):
            result.local_version = result.remote_version
            result.local_commit = result.remote_commit
            self._remember_comfy_check(result)
        QMessageBox.warning(self, "检查 ComfyUI 更新", message)

    def log(self, message: str) -> None:
        text = str(message or "").strip()
        if not text:
            return
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{stamp}] {text}")

    def _apply_runtime_logs(self, lines: list[str]) -> None:
        for line in lines:
            self.log(line)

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

        dest_row = QHBoxLayout()
        dest_row.addWidget(QLabel("剪切到："))
        self.dest_combo = QComboBox()
        self.dest_combo.currentIndexChanged.connect(self._on_dest_changed)
        dest_row.addWidget(self.dest_combo, stretch=1)
        layout.addLayout(dest_row)

        self.dest_hint = QLabel("")
        self.dest_hint.setWordWrap(True)
        layout.addWidget(self.dest_hint)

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

    def _build_workflow_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        header = QHBoxLayout()
        self.workflow_path_label = QLabel("未加载工作流")
        self.workflow_path_label.setWordWrap(True)
        header.addWidget(self.workflow_path_label, stretch=1)

        btn_repick = QPushButton("重新选择…")
        btn_repick.clicked.connect(self.open_workflow_from_exe_dir)
        header.addWidget(btn_repick)
        layout.addLayout(header)

        self.workflow_tip = QLabel(
            "下方为已加载的工作流内容。可检查缺少模型，或分享时按映射还原原名另存。"
        )
        self.workflow_tip.setWordWrap(True)
        layout.addWidget(self.workflow_tip)

        self.workflow_view = QPlainTextEdit()
        self.workflow_view.setReadOnly(True)
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(10)
        self.workflow_view.setFont(font)
        layout.addWidget(self.workflow_view, stretch=1)

        bottom = QHBoxLayout()
        self.check_models_btn = QPushButton("检查缺少模型")
        self.check_models_btn.setEnabled(False)
        self.check_models_btn.clicked.connect(self.check_missing_models)
        bottom.addWidget(self.check_models_btn)
        bottom.addStretch(1)
        self.share_btn = QPushButton("分享")
        self.share_btn.setMinimumWidth(140)
        self.share_btn.setEnabled(False)
        self.share_btn.clicked.connect(self.share_workflow)
        bottom.addWidget(self.share_btn)
        layout.addLayout(bottom)
        return page

    @property
    def _type_rows(self) -> dict[str, list[RowItem]]:
        return self._row_buckets[self._page_mode]

    def show_rename_page(self) -> None:
        self._switch_page_mode("rename")

    def show_migrate_page(self) -> None:
        if not self.local.libraries:
            QMessageBox.information(self, "提示", "还没有外部库。请先在设置里添加，并选定结构。")
            return
        self._switch_page_mode("migrate")

    def _switch_page_mode(self, mode: str) -> None:
        if getattr(self, "table", None) is not None:
            self._persist_current_type()
        self._page_mode = mode
        self.confirm_btn.setText(
            "确定（剪切到外部库）" if mode == "migrate" else "确定（全部类型剪切改名）"
        )
        self.stack.setCurrentIndex(0)
        self._reload_destinations()
        if self._current_type:
            self._ensure_migrate_rows(self._current_type)
            self._load_type_into_table(self._current_type)
        self._update_status()

    def show_workflow_page(self) -> None:
        self.stack.setCurrentIndex(1)

    def _about(self) -> None:
        QMessageBox.information(
            self,
            "关于",
            f"ComfyUIHelp {__version__}\nComfyUI 模型改名映射、缺少模型检查与工作流分享工具",
        )

    def open_settings(self) -> None:
        previous = self.settings.comfyui_dir
        dlg = SettingsDialog(self.settings, self, catalog=self.catalog)
        if dlg.exec():
            self.settings = dlg.result_settings()
            save_settings(self.settings)
            for line in dlg.result_logs():
                self.log(line)
            if previous.strip() != self.settings.comfyui_dir.strip():
                self.log(
                    f"models 目录已保存为 {self.settings.comfyui_dir}。"
                    f"ComfyUI 目录为 {self.settings.comfyui_root}。本程序不用重启。"
                )
            self._update_status()
            self.local = load_local()
            self._apply_runtime_logs(sync_libraries(self.settings.comfyui_dir, self.local))
            self.catalog = catalog_from_state(self.local)
            self._reload_types()
            self._reload_destinations()
            self._update_status()

    def _reload_types(self) -> None:
        self._persist_current_type()
        current = self.type_combo.currentText()
        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        types = self.catalog.canonical_names() if self.settings.comfyui_dir else []
        if types:
            self.type_combo.addItems(types)
        self.type_combo.blockSignals(False)

        if types:
            if current in types:
                self.type_combo.setCurrentText(current)
            self._current_type = self.type_combo.currentText()
            self._ensure_migrate_rows(self._current_type)
            self._load_type_into_table(self._current_type)
        else:
            self._current_type = ""
            self.table.clear_rows()
            if not self.settings.comfyui_dir:
                self.statusBar().showMessage("请先在设置中配置 models 目录")
            else:
                self.statusBar().showMessage("未从 folder_paths.py 读到模型目录，请检查 models 目录")

    def _persist_current_type(self) -> None:
        if not self._current_type:
            return
        self._type_rows[self._current_type] = self.table.collect_rows()

    def _load_type_into_table(self, typ: str) -> None:
        rows = self._type_rows.get(typ, [])
        self.table.set_error_originals(self._path_errors.get(typ, set()))
        self.table.load_rows(rows)

    def _on_type_changed(self, typ: str) -> None:
        if not typ:
            return
        self._persist_current_type()
        self._current_type = typ
        self._ensure_migrate_rows(typ)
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
                if row.ignored:
                    continue
                entries.append(
                    MapEntry(type=typ, original=row.original, renamed=row.renamed)
                )
        return entries

    def open_mapping_editor(self) -> None:
        dlg = MappingEditorDialog(self.settings, self.local.libraries, self)
        dlg.exec()
        self._update_status()

    def _reload_destinations(self) -> None:
        current = self.dest_combo.currentData()
        self.dest_combo.blockSignals(True)
        self.dest_combo.clear()
        if self._page_mode != "migrate":
            self.dest_combo.addItem("内部 models", "internal")
        for lib in self.local.libraries:
            self.dest_combo.addItem(f"外部 · {lib.path}（{lib.structure_label()}）", lib.path)
        restored = False
        for index in range(self.dest_combo.count()):
            if self.dest_combo.itemData(index) == current:
                self.dest_combo.setCurrentIndex(index)
                restored = True
                break
        if not restored and self.dest_combo.count():
            self.dest_combo.setCurrentIndex(0)
        self.dest_combo.blockSignals(False)
        self._on_dest_changed()

    def _on_dest_changed(self) -> None:
        lib = self._selected_library()
        if self._page_mode == "migrate":
            if lib is None:
                self.dest_hint.setText("内部迁移只能剪切到外部库。请先在设置里添加外部库。")
                return
            if lib.structure == "standard":
                self.dest_hint.setText(
                    "原名是内部该类型下的相对路径。修改名默认相同，文件进入外部库根上的同名类型目录。"
                )
                return
            self.dest_hint.setText(
                "原名是内部相对路径。comfyHelp 要把修改名写成 架构名/官方类型名/原相对路径，"
                "例如 SDXL/checkpoints/pony/xxx.safetensors。类型那一段写旧目录名时会改写到现用目录。"
            )
            return
        if lib is None:
            self.dest_hint.setText("拖入只读取文件名。修改名相对当前类型目录，文件进入内部 models 的该类型下。")
            return
        if lib.structure == "standard":
            self.dest_hint.setText("官方结构：修改名相对当前类型目录，文件进入该外部库根上的同名类型目录。")
            return
        self.dest_hint.setText(
            "comfyHelp：修改名从库根写起，必须是 架构名/官方类型名/后续路径，"
            "例如 SDXL/checkpoints/pony/xxx.safetensors。shared/类型/文件名 用于共享目录。"
            "旧目录名写在类型那一段时，会改写到现用目录。"
        )

    def _selected_library(self) -> LibraryRecord | None:
        data = self.dest_combo.currentData()
        if data in (None, "internal"):
            return None
        return self.local.active_by_path(str(data))

    def confirm_all(self) -> None:
        migrating = self._page_mode == "migrate"
        if migrating and not self.local.libraries:
            QMessageBox.warning(self, "提示", "还没有外部库，无法从内部迁出。")
            return
        if not migrating and not self.settings.download_dir:
            QMessageBox.warning(self, "提示", "请先设置下载目录")
            return
        if not self.settings.comfyui_dir:
            QMessageBox.warning(self, "提示", "请先设置 models 目录")
            return
        library = self._selected_library()
        if migrating and library is None:
            QMessageBox.warning(self, "提示", "内部迁移只能剪切到外部库。")
            return
        if self.dest_combo.currentData() not in (None, "internal") and library is None:
            QMessageBox.warning(self, "提示", "所选外部库已不在列表中，请重新选择。")
            return
        if not self.catalog.canonical_names():
            QMessageBox.warning(self, "提示", "还没有读到官方模型目录，请检查 models 目录。")
            return

        entries = self._collect_all_entries()
        if not entries:
            QMessageBox.information(self, "提示", "没有需要剪切的条目。已勾选忽略的行会留在原处。")
            return

        self._cut_library = library
        plans, path_errors = self._build_plans(entries, library)
        self._path_errors = path_errors
        if self._current_type:
            self._load_type_into_table(self._current_type)
        if path_errors:
            count = sum(len(v) for v in path_errors.values())
            QMessageBox.warning(
                self,
                "路径有误",
                f"有 {count} 条修改名未通过检查，已标红。本次不剪切、不写映射。",
            )
            return

        where = library.path if library is not None else "内部 models"
        action = "从内部 models 剪切到" if migrating else "剪切到"
        reply = QMessageBox.question(
            self,
            "确认",
            f"将把 {len(plans)} 个文件{action} {where}，并更新映射。是否继续？",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._prepare_library_dirs(library, plans)
        conflicts = self._cut_plans(plans)
        self._publish_yaml()
        self._resolve_conflicts(conflicts)
        self._update_status()

    def _prepare_library_dirs(self, library: LibraryRecord | None, plans: list[dict]) -> None:
        if library is None:
            return
        if library.structure == "standard" and not library.initialized:
            for line in ensure_standard_structure(library, self.catalog):
                self.log(line)
            library.initialized = 1
            save_local(self.local)
            return
        if library.structure != "comfyHelp":
            return
        seen: set[str] = set()
        for plan in plans:
            arch = str(plan.get("architecture") or "")
            if not arch or arch in seen:
                continue
            seen.add(arch)
            for line in ensure_architecture_structure(library, arch, self.catalog):
                self.log(line)

    def _publish_yaml(self) -> None:
        if write_extra_model_paths(self.settings.comfyui_dir, self.local, self.catalog):
            save_local(self.local)
            self.log("已更新 extra_model_paths.yaml，重启 ComfyUI 后才会重新挂载")

    def _canon_type(self, name: str) -> str:
        return self.catalog.canonical_of(name) or name

    def _ensure_migrate_rows(self, typ: str) -> None:
        if self._page_mode != "migrate" or not typ or typ in self._type_rows:
            return
        relatives = self._list_internal_relatives(typ)
        self._type_rows[typ] = [
            RowItem(original=rel, renamed=rel, ignored=rel.lower().endswith(".txt"))
            for rel in relatives
        ]
        ignored = sum(1 for rel in relatives if rel.lower().endswith(".txt"))
        self.log(f"{typ}：内部读到 {len(relatives)} 个文件，其中 {ignored} 个 txt 已勾选忽略")

    def _list_internal_relatives(self, ui_type: str) -> list[str]:
        found: list[str] = []
        seen: set[str] = set()
        for folder in self._internal_folders(ui_type):
            root = models_dir(self.settings.comfyui_dir) / folder
            if not root.is_dir():
                continue
            for file in root.rglob("*"):
                if not file.is_file():
                    continue
                rel = file.relative_to(root).as_posix()
                if rel.lower() in seen:
                    continue
                seen.add(rel.lower())
                found.append(rel)
        return sorted(found, key=str.lower)

    def _internal_source(self, ui_type: str, relative: str) -> Path | None:
        rel = relative.replace("\\", "/").strip("/")
        if not rel or ".." in rel.split("/"):
            return None
        for folder in self._internal_folders(ui_type):
            path = models_dir(self.settings.comfyui_dir) / folder / Path(rel)
            if path.is_file():
                return path
        return None

    def _internal_folders(self, ui_type: str) -> list[str]:
        key = self.catalog.key_for(ui_type) or ui_type
        names = list(self.catalog.internal_dir_names(key) or [])
        canon = self.catalog.canonical_of(ui_type) or ui_type
        ordered = [canon] + [name for name in names if name != canon]
        return ordered

    def _move_plan(self, plan: dict, entry: MapEntry, download: Path):
        source = plan.get("source")
        if source:
            return move_existing_file(Path(source), Path(plan["dest"]), Path(plan["root"]), entry)
        return cut_to_destination(download, Path(plan["dest"]), Path(plan["root"]), entry)

    def _build_plans(
        self,
        entries: list[MapEntry],
        library: LibraryRecord | None,
    ) -> tuple[list[dict], dict[str, set[str]]]:
        plans: list[dict] = []
        errors: dict[str, set[str]] = {}
        for entry in entries:
            if library is None:
                parsed = parse_internal_rename(entry.renamed)
                if not parsed.ok:
                    errors.setdefault(entry.type, set()).add(entry.original)
                    self.log(f"{entry.original}：{parsed.error}")
                    continue
                model_type = self._canon_type(entry.type)
                root = models_dir(self.settings.comfyui_dir) / model_type
                dest = root / parsed.full_relative
                plans.append(self._plan_dict(entry, parsed, model_type, dest, root, "internal", parsed.full_relative, ""))
                continue
            if self._page_mode == "migrate":
                source = self._internal_source(entry.type, entry.original)
                if source is None:
                    errors.setdefault(entry.type, set()).add(entry.original)
                    self.log(f"{entry.original}：内部 models 里没有这个相对路径")
                    continue
            if library.structure == "standard":
                parsed = parse_standard_rename(entry.type, entry.renamed, self.catalog)
            else:
                parsed = parse_comfyhelp_rename(entry.renamed, self.catalog, self.settings.comfyui_dir)
            if not parsed.ok:
                errors.setdefault(entry.type, set()).add(entry.original)
                self.log(f"{entry.original}：{parsed.error}")
                continue
            for note in parsed.notes:
                self.log(f"{entry.original}：{note}")
            root = Path(library.path)
            dest = root / parsed.full_relative
            plans.append(
                self._plan_dict(
                    entry,
                    parsed,
                    parsed.model_type,
                    dest,
                    root,
                    "external",
                    parsed.full_relative,
                    library.path,
                    source=source if self._page_mode == "migrate" else None,
                )
            )
        return plans, errors

    def _plan_dict(
        self,
        entry: MapEntry,
        parsed,
        model_type: str,
        dest: Path,
        root: Path,
        location: str,
        disk_path: str,
        library_path: str,
        source: Path | None = None,
    ) -> dict:
        if parsed.architecture or parsed.full_relative.lower().startswith("shared/"):
            shown = parsed.full_relative
        else:
            shown = parsed.mapped_name
        return {
            "ui_type": entry.type,
            "model_type": model_type,
            "original": entry.original,
            "user_path": shown,
            "mapped": parsed.mapped_name,
            "dest": dest,
            "root": root,
            "location": location,
            "disk_path": disk_path,
            "library_path": library_path,
            "architecture": parsed.architecture,
            "source": source,
        }

    def _known_keys(self) -> set[tuple[str, str]]:
        return {
            (self._canon_type(item.type).lower(), item.original.lower())
            for item in load_mapping()
        }

    def _cut_plans(self, plans: list[dict]) -> list[ConflictRow]:
        """剪切可以通过的项。返回需要用户处理的同名项。"""
        known = self._known_keys()
        ok_entries: list[MapEntry] = []
        ok_ui: list[tuple[str, str]] = []
        conflicts: list[ConflictRow] = []
        fails: list[str] = []
        download = Path(self.settings.download_dir)

        for plan in plans:
            key = (plan["model_type"].lower(), plan["original"].lower())
            if plan.get("source") is None and key in known:
                conflicts.append(
                    ConflictRow(
                        kind="mapped",
                        ui_type=plan["ui_type"],
                        model_type=plan["model_type"],
                        original=plan["original"],
                        user_path=plan["user_path"],
                        detail="以前已经安装过（映射中有同类型同原名），只能忽略",
                    )
                )
                continue
            if Path(plan["dest"]).exists():
                conflicts.append(
                    ConflictRow(
                        kind="exists",
                        ui_type=plan["ui_type"],
                        model_type=plan["model_type"],
                        original=plan["original"],
                        user_path=plan["user_path"],
                        detail="修改后的目标文件已存在，请改路径或忽略",
                    )
                )
                continue
            entry = self._entry_from_plan(plan)
            result = self._move_plan(plan, entry, download)
            if not result.ok:
                fails.append(f"{plan['original']}: {result.message}")
                self.log(f"{plan['original']} 剪切失败：{result.message}")
                continue
            ok_entries.append(entry)
            ok_ui.append((plan["ui_type"], plan["original"]))
            known.add(key)
            self.log(f"已剪切 {plan['original']} → {plan['dest']}")

        if ok_entries:
            save_mapping(upsert_entries(load_mapping(), ok_entries))
            self._remove_installed(ok_ui)
        if fails:
            QMessageBox.warning(self, "剪切失败", "\n".join(fails[:20]))
        elif ok_entries and not conflicts:
            QMessageBox.information(self, "完成", f"已剪切 {len(ok_entries)} 个文件")
        return conflicts

    def _entry_from_plan(self, plan: dict) -> MapEntry:
        return MapEntry(
            type=plan["model_type"],
            original=plan["original"],
            renamed=plan["mapped"],
            location=plan["location"],
            disk_path=plan["disk_path"],
            library_path=plan["library_path"],
        )

    def _remove_installed(self, keys: list[tuple[str, str]]) -> None:
        keyset = set(keys)
        for typ in list(self._type_rows.keys()):
            self._type_rows[typ] = [
                row for row in self._type_rows[typ] if (typ, row.original) not in keyset
            ]
            self._path_errors[typ] = {
                name for name in self._path_errors.get(typ, set()) if (typ, name) not in keyset
            }
        if self._current_type:
            self._load_type_into_table(self._current_type)

    def _resolve_conflicts(self, conflicts: list[ConflictRow]) -> None:
        pending = conflicts
        while pending:
            dlg = CutConflictDialog(pending, self)
            if not dlg.exec():
                return
            pending = self._retry_conflicts(dlg.result_rows())
            self._publish_yaml()

    def _retry_conflicts(self, rows: list[ConflictRow]) -> list[ConflictRow]:
        library = self._cut_library
        known = self._known_keys()
        download = Path(self.settings.download_dir)
        still: list[ConflictRow] = []
        ok_entries: list[MapEntry] = []
        ok_ui: list[tuple[str, str]] = []

        for row in rows:
            self._update_row_path(row.ui_type, row.original, row.user_path)
            if row.ignore:
                continue
            if library is None:
                parsed = parse_internal_rename(row.user_path)
            elif library.structure == "standard":
                parsed = parse_standard_rename(row.ui_type, row.user_path, self.catalog)
            else:
                parsed = parse_comfyhelp_rename(row.user_path, self.catalog, self.settings.comfyui_dir)
            if not parsed.ok:
                still.append(
                    ConflictRow(
                        kind="exists",
                        ui_type=row.ui_type,
                        model_type=row.model_type,
                        original=row.original,
                        user_path=row.user_path,
                        detail=parsed.error or "修改名写错了",
                    )
                )
                continue
            for note in parsed.notes:
                self.log(f"{row.original}：{note}")
            if library is None:
                model_type = self._canon_type(row.ui_type)
                root = models_dir(self.settings.comfyui_dir) / model_type
                dest = root / parsed.full_relative
                disk_path = parsed.full_relative
                location = "internal"
                library_path = ""
            else:
                model_type = parsed.model_type
                root = Path(library.path)
                dest = root / parsed.full_relative
                disk_path = parsed.full_relative
                location = "external"
                library_path = library.path
            source = None
            if self._page_mode == "migrate":
                source = self._internal_source(row.ui_type, row.original)
                if source is None:
                    still.append(
                        ConflictRow(
                            kind="exists",
                            ui_type=row.ui_type,
                            model_type=model_type,
                            original=row.original,
                            user_path=parsed.full_relative,
                            detail="内部 models 里没有这个相对路径",
                        )
                    )
                    continue
            key = (model_type.lower(), row.original.lower())
            if source is None and (row.kind == "mapped" or key in known):
                still.append(
                    ConflictRow(
                        kind="mapped",
                        ui_type=row.ui_type,
                        model_type=model_type,
                        original=row.original,
                        user_path=parsed.full_relative,
                        detail="以前已经安装过（映射中有同类型同原名），只能忽略",
                    )
                )
                continue
            if dest.exists():
                still.append(
                    ConflictRow(
                        kind="exists",
                        ui_type=row.ui_type,
                        model_type=model_type,
                        original=row.original,
                        user_path=parsed.full_relative,
                        detail="修改后的目标文件已存在，请改路径或忽略",
                    )
                )
                continue
            entry = MapEntry(
                type=model_type,
                original=row.original,
                renamed=parsed.mapped_name,
                location=location,
                disk_path=disk_path,
                library_path=library_path,
            )
            result = self._move_plan({"source": source, "dest": dest, "root": root}, entry, download)
            if not result.ok:
                still.append(
                    ConflictRow(
                        kind="exists",
                        ui_type=row.ui_type,
                        model_type=model_type,
                        original=row.original,
                        user_path=parsed.full_relative,
                        detail=result.message,
                    )
                )
                continue
            ok_entries.append(entry)
            ok_ui.append((row.ui_type, row.original))
            known.add(key)
            self.log(f"已剪切 {row.original} → {dest}")

        if ok_entries:
            save_mapping(upsert_entries(load_mapping(), ok_entries))
            self._remove_installed(ok_ui)
            if library is not None and library.structure == "comfyHelp":
                arches = {item.disk_path.split("/", 1)[0] for item in ok_entries if "/" in item.disk_path}
                for arch in arches:
                    if arch.lower() == "shared":
                        continue
                    for line in ensure_architecture_structure(library, arch, self.catalog):
                        self.log(line)
        return still

    def _update_row_path(self, ui_type: str, original: str, user_path: str) -> None:
        rows = self._type_rows.get(ui_type, [])
        for row in rows:
            if row.original == original:
                row.renamed = user_path
        if self._current_type == ui_type:
            self._load_type_into_table(ui_type)

    def _load_workflow_into_ui(self, path: str) -> bool:
        try:
            data = load_workflow(path)
            text = json.dumps(data, ensure_ascii=False, indent=2)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "错误", f"无法读取工作流：{exc}")
            return False
        self._loaded_workflow_path = Path(path)
        self._loaded_workflow_data = data
        self.workflow_path_label.setText(f"已加载：{path}")
        self.workflow_view.setPlainText(text)
        self.share_btn.setEnabled(True)
        self.check_models_btn.setEnabled(True)
        self.show_workflow_page()
        return True

    def open_model_search(self) -> None:
        dlg = ModelSearchDialog(self)
        dlg.exec()

    def open_extension_manager(self) -> None:
        self.settings = load_settings()
        self._update_status()
        if not self.settings.comfyui_dir:
            QMessageBox.warning(self, "提示", "请先设置 models 目录")
            return
        ExtensionDialog(self.settings.comfyui_dir, self).exec()

    def open_workflow_from_exe_dir(self) -> None:
        """文件 → 打开 → 工作流：默认 exe/工具根目录。"""
        start = tool_root()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开工作流",
            str(start),
            "JSON 工作流 (*.json);;所有文件 (*.*)",
        )
        if not path:
            return
        if self._load_workflow_into_ui(path):
            self.statusBar().showMessage("工作流已加载，可检查缺少模型或分享")

    def pick_workflow_for_share(self) -> None:
        if not self.settings.comfyui_dir:
            QMessageBox.warning(self, "提示", "请先设置 models 目录")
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
        if self._load_workflow_into_ui(path):
            self.statusBar().showMessage("工作流已加载，点击「分享」另存还原版")

    def check_missing_models(self) -> None:
        if not self.settings.comfyui_dir:
            QMessageBox.warning(self, "提示", "请先设置 models 目录")
            return
        if self._loaded_workflow_data is None or self._loaded_workflow_path is None:
            QMessageBox.warning(self, "提示", "请先打开工作流")
            return

        refs = extract_model_refs(self._loaded_workflow_data)
        if not refs:
            QMessageBox.information(self, "提示", "工作流中未识别到模型文件引用。")
            return

        items = build_missing_items(
            self.settings.comfyui_dir,
            refs,
            self.catalog,
            self.local.libraries,
        )
        if not items:
            QMessageBox.information(
                self,
                "检查结果",
                f"共识别 {len(refs)} 个模型引用，本地均已存在（精确路径匹配）。",
            )
            return

        dlg = MissingModelsDialog(items, self)
        # 打开后自动检索未勾选项的公开直链
        dlg.start_search()
        if dlg.exec():
            reps = dlg.replacements()
            if not reps:
                return
            new_data, count = apply_model_replacements(self._loaded_workflow_data, reps)
            try:
                save_workflow(new_data, self._loaded_workflow_path)
            except OSError as exc:
                QMessageBox.critical(self, "错误", f"写回工作流失败：{exc}")
                return
            self._loaded_workflow_data = new_data
            self.workflow_view.setPlainText(
                json.dumps(new_data, ensure_ascii=False, indent=2)
            )
            QMessageBox.information(
                self,
                "匹配完成",
                f"已写回 {self._loaded_workflow_path}\n替换次数：{count}",
            )

    def share_workflow(self) -> None:
        if not self.settings.share_dir:
            QMessageBox.warning(self, "提示", "请先设置分享工作流目录")
            return
        if self._loaded_workflow_data is None or self._loaded_workflow_path is None:
            QMessageBox.warning(self, "提示", "请先打开工作流")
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
            f"models: {self.settings.comfyui_dir or '未设置'}",
            f"外部库: {len(self.local.libraries)}",
            f"分享: {self.settings.share_dir or '未设置'}",
            f"映射条目: {len(load_mapping())}",
        ]
        self.statusBar().showMessage(" | ".join(parts))
