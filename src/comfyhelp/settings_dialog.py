"""设置对话框。左边三项，确定时一起保存。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .comfy_update.comfyui_update import DESKTOP_EXE_NAME, desktop_exe, desktop_exe_dialog_start
from .common.config import AppSettings
from .common.desktop_output import write_desktop_output_dir
from .common.i18n import LANGUAGE_CHOICES, t
from .common.win_startup import set_startup_enabled, startup_enabled, startup_supported
from .models.folder_catalog import FolderCatalog
from .models.library_layout import ensure_standard_structure
from .models.local_store import LibraryRecord, LocalState, load_local, norm_dir, save_local
from .theme.custom_theme import (
    THEME_COLORS,
    THEME_GROUPS,
    install_theme_package,
    installed_package_dir,
    read_theme_colors,
    theme_js_path,
    theme_script_path,
    write_theme_colors,
)


class SettingsDialog(QDialog):
    def __init__(
        self,
        settings: AppSettings,
        parent=None,
        *,
        first_run: bool = False,
        catalog: FolderCatalog | None = None,
        page: int = 0,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("首次运行设置") if first_run else t("设置"))
        self.setFixedSize(920, 560)
        self.setSizeGripEnabled(False)
        self._settings = settings
        self._first_run = first_run
        self._catalog = catalog or FolderCatalog()
        self._state = load_local()
        self._logs: list[str] = []
        self._color_buttons: dict[str, QPushButton] = {}
        self._theme_ready = False
        self._anchors: list[QWidget] = []
        self._lock_nav = False
        self._placed = False

        self.nav = QListWidget()
        self.nav.addItems([t("常规"), t("路径管理"), t("个性化配置")])
        self.nav.setFixedWidth(148)
        self.nav.setFrameShape(QFrame.Shape.NoFrame)
        self.nav.setStyleSheet(
            "QListWidget { outline: none; border: none; background: transparent; }"
            "QListWidget::item { padding: 8px 10px; color: #c8c8c8; border: none; }"
            "QListWidget::item:selected { color: #8ecfff; background: transparent; border: none; }"
            "QListWidget::item:focus { outline: none; border: none; }"
        )
        self.nav.currentRowChanged.connect(self._scroll_to)

        content = QWidget()
        content.setMinimumWidth(0)
        content.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        content_layout = QVBoxLayout(content)
        content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._content = content
        self._add_general(content_layout)
        self._add_paths(content_layout)
        self._add_theme(content_layout)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(content)
        self.scroll.verticalScrollBar().valueChanged.connect(self._sync_nav)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("确定"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t("取消"))
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        body = QHBoxLayout()
        body.addWidget(self.nav)
        body.addWidget(self.scroll, stretch=1)
        layout = QVBoxLayout(self)
        layout.addLayout(body, stretch=1)
        layout.addWidget(buttons)
        self.nav.blockSignals(True)
        self.nav.setCurrentRow(page if 0 <= page < self.nav.count() else 0)
        self.nav.blockSignals(False)
        self._highlight_nav()

    def result_settings(self) -> AppSettings:
        legacy = self._settings.external_models_dir.strip()
        if legacy and self._state.active_by_path(legacy):
            legacy = ""
        return AppSettings(
            download_dir=self.download_edit.text().strip(),
            comfyui_dir=self.comfyui_edit.text().strip(),
            share_dir=self.share_edit.text().strip(),
            external_models_dir=legacy,
            output_dir=self.output_edit.text().strip(),
            language=str(self.language_combo.currentData() or "zh-CN"),
            comfyui_launch_dir=self.launch_edit.text().strip(),
        )

    def result_logs(self) -> list[str]:
        return list(self._logs)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        content_layout = self._content.layout()
        if content_layout is not None:
            content_layout.activate()
        if not self._placed:
            self._placed = True
            self._scroll_to(self.nav.currentRow())

    def _scroll_to(self, index: int) -> None:
        if index < 0 or index >= len(self._anchors):
            return
        anchor = self._anchors[index]
        y = anchor.mapTo(self._content, QPoint(0, 0)).y()
        bar = self.scroll.verticalScrollBar()
        self._lock_nav = True
        bar.setValue(y)
        self._lock_nav = False
        self._highlight_nav()

    def _highlight_nav(self) -> None:
        row = self.nav.currentRow()
        active = QColor("#8ecfff")
        idle = QColor("#c8c8c8")
        for index in range(self.nav.count()):
            item = self.nav.item(index)
            if item is None:
                continue
            font = item.font()
            font.setBold(index == row)
            item.setFont(font)
            item.setForeground(active if index == row else idle)

    def _sync_nav(self, value: int) -> None:
        if self._lock_nav or not self._anchors:
            return
        current = 0
        for index, anchor in enumerate(self._anchors):
            y = anchor.mapTo(self._content, QPoint(0, 0)).y()
            if y <= value + 12:
                current = index
        if self.nav.currentRow() == current:
            return
        self.nav.blockSignals(True)
        self.nav.setCurrentRow(current)
        self.nav.blockSignals(False)
        self._highlight_nav()

    def _section_title(self, layout: QVBoxLayout, text: str) -> None:
        if self._anchors:
            layout.addSpacing(36)
        title = QLabel(text)
        font = title.font()
        font.setBold(True)
        font.setPointSize(font.pointSize() + 2)
        title.setFont(font)
        layout.addWidget(title)
        self._anchors.append(title)
        self._separator(layout)

    def _separator(self, layout: QVBoxLayout) -> None:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(line)

    def _indented(self, layout: QVBoxLayout) -> QVBoxLayout:
        inner = QVBoxLayout()
        inner.setContentsMargins(28, 0, 0, 0)
        layout.addLayout(inner)
        return inner

    def _add_general(self, layout: QVBoxLayout) -> None:
        self._section_title(layout, t("常规"))
        body = self._indented(layout)
        self.startup_check = QCheckBox(t("开机启动"))
        self.startup_check.setChecked(startup_enabled())
        self.startup_check.setEnabled(startup_supported())
        tip = self._wrap(t("勾选后登录 Windows 时启动本工具。取消则不再自动启动。"))
        body.addWidget(self.startup_check)
        body.addWidget(tip)
        body.addSpacing(16)
        form = QFormLayout()
        self.language_combo = QComboBox()
        current = self._settings.language or "zh-CN"
        selected = 0
        for index, (code, label) in enumerate(LANGUAGE_CHOICES):
            self.language_combo.addItem(label, code)
            if code == current:
                selected = index
        self.language_combo.setCurrentIndex(selected)
        form.addRow(t("语言"), self.language_combo)
        body.addLayout(form)
        language_tip = self._wrap(t("界面语言。点确定后主窗口立即切换。已经打开的其他窗口要重新打开。"))
        body.addWidget(language_tip)

    def _add_paths(self, layout: QVBoxLayout) -> None:
        self._section_title(layout, t("路径管理"))
        self.download_edit = QLineEdit(self._settings.download_dir)
        self.comfyui_edit = QLineEdit(self._settings.comfyui_dir)
        self.launch_edit = QLineEdit(self._settings.comfyui_launch_dir)
        self.share_edit = QLineEdit(self._settings.share_dir)
        self.output_edit = QLineEdit(self._settings.output_dir)

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.addRow(t("下载目录"), self._row_with_browse(self.download_edit))
        form.addRow(t("models 目录"), self._row_with_browse(self.comfyui_edit, t("选择 models 目录")))
        form.addRow(t("ComfyUI 目录"), self._row_with_browse(self.launch_edit, on_browse=self._browse_desktop_exe))
        form.addRow(t("分享工作流目录"), self._row_with_browse(self.share_edit))
        form.addRow(t("output 路径"), self._row_with_browse(self.output_edit, t("选择 output 目录")))

        self.library_list = QListWidget()
        self._reload_library_list()

        lib_buttons = QHBoxLayout()
        btn_add = QPushButton(t("添加外部库…"))
        btn_add.clicked.connect(self._add_library)
        btn_remove = QPushButton(t("从列表移除"))
        btn_remove.clicked.connect(self._remove_library)
        lib_buttons.addWidget(btn_add)
        lib_buttons.addWidget(btn_remove)
        lib_buttons.addStretch(1)

        legacy = self._settings.external_models_dir.strip()
        legacy_text = ""
        if legacy and self._state.active_by_path(legacy) is None:
            legacy_text = f"设置里还有旧的外部目录 {legacy}。请用「添加外部库」重新选择并确定结构，程序不会猜测结构。"

        tip = self._wrap(
            t(
                "每条外部库添加时选定结构，确定后路径和结构不能再改。ComfyUI 自己的下载仍进内部 models。"
                "ComfyUI 目录、分享工作流目录和 output 路径可以留空。"
                "ComfyUI 目录必须是 Comfy Desktop.exe 所在目录。浏览只能选择这个程序，保存的是它所在的目录。"
                "output 路径填写后会写入 Comfy Desktop 的输出目录，重启桌面版后生效。"
            )
        )
        self.legacy_label = QLabel(legacy_text)
        self.legacy_label.setWordWrap(True)

        self.library_list.setFixedHeight(160)
        self.library_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        body = self._indented(layout)
        body.addLayout(form)
        body.addWidget(tip)
        if legacy_text:
            body.addWidget(self.legacy_label)
        body.addSpacing(36)
        self._separator(body)
        body.addWidget(QLabel(t("外部模型库")))
        libraries = self._indented(body)
        libraries.addWidget(self.library_list)
        libraries.addLayout(lib_buttons)

    def _add_theme(self, layout: QVBoxLayout) -> None:
        self._section_title(layout, t("个性化配置"))
        note = self._wrap(
            t(
                "这些颜色写入主题脚本。custom_nodes 里已经有 ComfyUI-GlobalBorders 时，确定会把该目录覆盖过去。"
                "还没有时不新建，用菜单「扩展 → comfy自定制 → 导入」。覆盖后要重启 ComfyUI。"
            )
        )
        body = self._indented(layout)
        body.addWidget(note)
        colors = read_theme_colors()
        self._theme_ready = True
        labels = dict(THEME_COLORS)
        for index, (title, keys) in enumerate(THEME_GROUPS):
            body.addSpacing(36)
            if index:
                self._separator(body)
            heading = QLabel(t(title))
            font = heading.font()
            font.setBold(True)
            heading.setFont(font)
            body.addWidget(heading)
            rows = self._indented(body)
            for key in keys:
                self._add_color_row(rows, key, t(labels[key]), colors[key])

    def _add_color_row(self, layout: QVBoxLayout, key: str, label: str, hex_color: str) -> None:
        row = QHBoxLayout()
        row.addWidget(QLabel(label), stretch=1)
        button = QPushButton(hex_color)
        button.setFixedWidth(140)
        self._paint_swatch(button, hex_color)
        button.clicked.connect(lambda _checked=False, item=button, name=label: self._pick_color(item, name))
        self._color_buttons[key] = button
        row.addWidget(button)
        layout.addLayout(row)

    def _paint_swatch(self, button: QPushButton, hex_color: str) -> None:
        color = QColor(hex_color)
        text = "#000000" if color.lightness() > 140 else "#ffffff"
        button.setText(hex_color)
        button.setStyleSheet(f"background-color: {hex_color}; color: {text};")

    def _pick_color(self, button: QPushButton, title: str) -> None:
        current = QColor(button.text())
        chosen = QColorDialog.getColor(current, self, title)
        if not chosen.isValid():
            return
        self._paint_swatch(button, chosen.name())

    def _wrap(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setMinimumWidth(0)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        return label

    def _row_with_browse(self, edit: QLineEdit, title: str = "", on_browse=None):
        edit.setMinimumWidth(0)
        edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout()
        row.addWidget(edit, stretch=1)
        btn = QPushButton(t("浏览…"))
        btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if on_browse is None:
            btn.clicked.connect(lambda _checked=False, caption=title or t("选择目录"): self._browse(edit, caption))
        else:
            btn.clicked.connect(on_browse)
        row.addWidget(btn)
        return row

    def _browse(self, edit: QLineEdit, title: str = "选择目录") -> None:
        start = edit.text().strip() or str(self._settings.comfyui_dir or "")
        path = QFileDialog.getExistingDirectory(self, title, start)
        if path:
            edit.setText(path)

    def _browse_desktop_exe(self) -> None:
        start = desktop_exe_dialog_start(self.launch_edit.text())
        path, _selected = QFileDialog.getOpenFileName(
            self,
            t("选择 Comfy Desktop.exe"),
            start,
            f"{DESKTOP_EXE_NAME} ({DESKTOP_EXE_NAME})",
        )
        if not path:
            return
        chosen = Path(path)
        if chosen.name != DESKTOP_EXE_NAME:
            QMessageBox.warning(self, t("提示"), t("只能选择 Comfy Desktop.exe。"))
            return
        self.launch_edit.setText(str(chosen.parent))

    def _reload_library_list(self) -> None:
        self.library_list.clear()
        for item in self._state.libraries:
            text = f"{item.path}    {t(item.structure_label())}"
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

    def _chosen_colors(self) -> dict[str, str]:
        colors: dict[str, str] = {}
        for key, _label in THEME_COLORS:
            text = self._color_buttons[key].text().strip()
            color = QColor(text)
            if not color.isValid():
                raise ValueError(f"颜色无效：{text}")
            colors[key] = color.name()
        return colors

    def _on_accept(self) -> None:
        result = self.result_settings()
        launch_dir = result.comfyui_launch_dir.strip()
        if launch_dir and not desktop_exe(launch_dir).is_file():
            QMessageBox.warning(
                self,
                t("提示"),
                t("ComfyUI 目录必须是 Comfy Desktop.exe 所在目录。"),
            )
            self.nav.setCurrentRow(1)
            return
        if not result.is_complete():
            QMessageBox.warning(
                self,
                t("提示"),
                t("请填写下载目录和 models 目录。ComfyUI 目录、分享工作流目录和 output 路径可以留空。"),
            )
            self.nav.setCurrentRow(1)
            return
        if self._theme_ready:
            try:
                colors = self._chosen_colors()
            except ValueError as exc:
                QMessageBox.warning(self, "提示", f"保存颜色失败：{exc}")
                self.nav.setCurrentRow(2)
                return
            script = theme_script_path(result.comfyui_dir)
            if script is None:
                self._logs.append("没有主题脚本，设置里显示的是默认颜色，这次没有写入文件。")
            else:
                try:
                    write_theme_colors(colors, script)
                except (OSError, ValueError) as exc:
                    QMessageBox.warning(self, "提示", f"保存颜色失败：{exc}")
                    self.nav.setCurrentRow(2)
                    return
                self._logs.append(f"已更新颜色：{script}")
            installed = installed_package_dir(result.comfyui_dir)
            if script == theme_js_path() and installed.is_dir():
                ok, message = install_theme_package(result.comfyui_dir)
                if not ok:
                    QMessageBox.warning(self, "提示", message)
                    self.nav.setCurrentRow(2)
                    return
                self._logs.append(message)
            elif script is not None:
                self._logs.append("custom_nodes 里还没有 ComfyUI-GlobalBorders，颜色只写入了主题脚本。")
        try:
            set_startup_enabled(self.startup_check.isChecked())
        except OSError as exc:
            QMessageBox.warning(self, "提示", f"开机启动没有改成：{exc}")
            self.nav.setCurrentRow(0)
            return
        output_error = write_desktop_output_dir(result.output_dir)
        if output_error:
            self._logs.append(output_error)
        elif result.output_dir:
            self._logs.append(f"已写入 Comfy Desktop 输出目录：{result.output_dir}")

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
