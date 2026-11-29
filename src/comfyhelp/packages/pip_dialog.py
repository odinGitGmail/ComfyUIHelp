"""Python 包管理：只操作 ComfyUI 自带虚拟环境。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QBrush, QColor, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..common.i18n import t
from ..common.paths import comfyui_root
from .pip_packages import (
    PackageStopped,
    current_work_generation,
    install_package,
    is_pinned,
    list_installed,
    load_package_latest,
    parse_requirement,
    pypi_info,
    remember_package,
    stop_package_work,
    sync_package_versions,
    uninstall_package,
    venv_python,
)
from ..common.table_sort import SORT_ROLE, SortKeyItem, enable_header_sort, resort_table

_YELLOW = QColor("#e6c200")


def _detach_worker(worker: QThread | None) -> None:
    if worker is None:
        return
    worker.requestInterruption()
    try:
        worker.disconnect()
    except (RuntimeError, TypeError):
        pass


class _ListWorker(QThread):
    finished_ok = Signal(list)
    finished_err = Signal(str)

    def __init__(self, python) -> None:
        super().__init__()
        self._python = python

    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        generation = current_work_generation()
        try:
            self.finished_ok.emit(list_installed(self._python, generation))
        except PackageStopped:
            return
        except RuntimeError as exc:
            self.finished_err.emit(str(exc))


class _LatestWorker(QThread):
    one = Signal(str, str, str, str)
    stopped = Signal()

    def __init__(self, rows: list[tuple[str, str]]) -> None:
        super().__init__()
        self._rows = rows

    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        generation = current_work_generation()
        for name, installed in self._rows:
            if self.isInterruptionRequested():
                return
            latest = ""
            latest_day = ""
            installed_day = ""
            try:
                _project, _summary, latest, releases = pypi_info(name, generation)
                days = {version: day for version, day in releases}
                latest_day = days.get(latest, "")
                installed_day = days.get(installed, "")
            except PackageStopped:
                return
            except RuntimeError:
                latest = ""
            self.one.emit(name, latest, latest_day, installed_day)
        self.stopped.emit()


class _SearchWorker(QThread):
    finished_ok = Signal(object)
    finished_err = Signal(str)

    def __init__(self, name: str, selected: str) -> None:
        super().__init__()
        self._name = name
        self._selected = selected

    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        generation = current_work_generation()
        try:
            project, summary, latest, rows = pypi_info(self._name, generation)
        except PackageStopped:
            return
        except RuntimeError as exc:
            self.finished_err.emit(str(exc))
            return
        self.finished_ok.emit((project, summary, latest, rows, self._selected))


class _BatchUpdateWorker(QThread):
    step = Signal(int, int, str)
    finished_ok = Signal(list)

    def __init__(self, comfyui_dir: str, names: list[str]) -> None:
        super().__init__()
        self._dir = comfyui_dir
        self._names = names

    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        generation = current_work_generation()
        lines: list[str] = []
        total = len(self._names)
        for index, name in enumerate(self._names, start=1):
            if self.isInterruptionRequested():
                return
            self.step.emit(index, total, name)
            try:
                install_package(self._dir, name, generation=generation)
                lines.append(f"{name} 已更新")
            except PackageStopped:
                return
            except Exception as exc:
                lines.append(f"{name}：{exc}")
        self.finished_ok.emit(lines)


class _ActionWorker(QThread):
    progress = Signal(int)
    finished_ok = Signal(str)
    finished_err = Signal(str)

    def __init__(self, comfyui_dir: str, action: str, name: str, version: str = "") -> None:
        super().__init__()
        self._dir = comfyui_dir
        self._action = action
        self._name = name
        self._version = version

    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        generation = current_work_generation()
        report = self.progress.emit
        try:
            if self._action == "uninstall":
                uninstall_package(self._dir, self._name, on_progress=report, generation=generation)
            else:
                install_package(self._dir, self._name, self._version, on_progress=report, generation=generation)
        except PackageStopped:
            return
        except Exception as exc:
            self.finished_err.emit(str(exc) or exc.__class__.__name__)
            return
        self.finished_ok.emit(self._name)


class PipDialog(QDialog):
    def __init__(self, comfyui_dir: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Python包管理"))
        self.resize(1280, 680)
        self._dir = comfyui_dir
        self._python = venv_python(comfyui_dir)
        self._rows: list[tuple[str, str]] = []
        self._latest: dict[str, str] = {}
        self._latest_day: dict[str, str] = {}
        self._installed_day: dict[str, str] = {}
        self._installed: set[str] = set()
        self._list_worker: _ListWorker | None = None
        self._latest_worker: _LatestWorker | None = None
        self._search_worker: _SearchWorker | None = None
        self._action: _ActionWorker | None = None
        self._batch: _BatchUpdateWorker | None = None
        self._bar: QProgressBar | None = None
        self._bar_row: int | None = None

        root = comfyui_root(comfyui_dir)
        python_text = str(self._python) if self._python is not None else str(root / ".venv" / "Scripts" / "python.exe")
        self.path_label = QLabel(f"{t('解释器：')}{python_text}")
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.bottom_bar = QProgressBar()
        self.bottom_bar.setTextVisible(True)
        self.bottom_bar.setVisible(False)

        tabs = QTabWidget()
        tabs.addTab(self._build_installed(), t("已安装"))
        tabs.addTab(self._build_search(), t("搜索安装"))
        layout = QVBoxLayout(self)
        layout.addWidget(self.path_label)
        layout.addWidget(tabs, stretch=1)
        layout.addWidget(self.bottom_bar)
        layout.addWidget(self.status)
        if self._python is None:
            self.status.setText("找不到 ComfyUI 的虚拟环境，不能安装包。")
            return
        self._reload()

    def _build_installed(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        top = QHBoxLayout()
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText(t("筛选已安装的包…"))
        self.filter_edit.textChanged.connect(self._apply_filter)
        top.addWidget(self.filter_edit, stretch=1)
        self.btn_check = QPushButton(t("检查更新"))
        self.btn_check.clicked.connect(self._check_updates)
        top.addWidget(self.btn_check)
        layout.addLayout(top)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            [t("包名"), t("当前版本"), t("当前日期"), t("最新版本"), t("最新日期"), t("更新"), t("卸载")]
        )
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(False)
        for index, width in {0: 220, 1: 120, 2: 110, 3: 120, 4: 110, 5: 72, 6: 72}.items():
            header.resizeSection(index, width)
        enable_header_sort(self.table, lambda: self._apply_filter(self.filter_edit.text()))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(lambda pos: self._copy_name_menu(self.table, pos, 0))
        layout.addWidget(self.table, stretch=1)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.btn_update_all = QPushButton(t("一键更新"))
        self.btn_update_all.clicked.connect(self._update_all)
        bottom.addWidget(self.btn_update_all)
        layout.addLayout(bottom)
        return page

    def _build_search(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(t("包名，例如 numba 或 numba==0.60.0"))
        self.search_edit.returnPressed.connect(self._search)
        row.addWidget(self.search_edit, stretch=1)
        self.btn_search = QPushButton(t("搜索"))
        self.btn_search.clicked.connect(self._search)
        row.addWidget(self.btn_search)
        layout.addLayout(row)
        self.search_table = QTableWidget(0, 5)
        self.search_table.setHorizontalHeaderLabels([t("包名"), t("简介"), t("版本"), t("安装"), t("状态")])
        self.search_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.search_table.verticalHeader().setVisible(False)
        self.search_table.setTextElideMode(Qt.TextElideMode.ElideNone)
        header = self.search_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for index, width in {0: 220, 1: 420, 2: 240, 3: 72, 4: 90}.items():
            header.resizeSection(index, width)
        self.search_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.search_table.customContextMenuRequested.connect(
            lambda pos: self._copy_name_menu(self.search_table, pos, 0)
        )
        layout.addWidget(self.search_table, stretch=1)
        return page

    def _reload(self) -> None:
        if self._python is None or (self._list_worker is not None and self._list_worker.isRunning()):
            return
        self.status.setText("正在读取已安装的包…")
        self._list_worker = _ListWorker(self._python)
        self._list_worker.finished_ok.connect(self._list_ready)
        self._list_worker.finished_err.connect(self._list_failed)
        self._list_worker.start()

    def _list_ready(self, rows: list) -> None:
        self._rows = [(str(name), str(version)) for name, version in rows if isinstance(name, str)]
        self._installed = {name.lower() for name, _version in self._rows}
        saved = load_package_latest(self._python)
        if saved is None:
            self._latest = {}
            self._latest_day = {}
            self._installed_day = {}
            self._fill()
            self.status.setText(f"共 {len(self._rows)} 个包。没有配置文件，正在检查并写入…")
            self._check_updates()
            return
        self._latest = {}
        self._latest_day = {}
        self._installed_day = {}
        for name, version in self._rows:
            record = saved.get(name.lower())
            if record is None:
                continue
            stored_version, version_day, latest, latest_day = record
            self._latest[name.lower()] = latest
            self._latest_day[name.lower()] = latest_day
            self._installed_day[name.lower()] = version_day if stored_version == version else ""
        sync_package_versions(self._python, self._rows)
        self._fill()
        self.status.setText(f"共 {len(self._rows)} 个包，{len(self._pending_updates())} 个可更新。")

    def _copy_name_menu(self, table: QTableWidget, pos, name_column: int) -> None:
        index = table.indexAt(pos)
        if not index.isValid() or index.column() != name_column:
            return
        item = table.item(index.row(), name_column)
        if item is None or not item.text().strip():
            return
        name = item.text().strip()
        menu = QMenu(self)
        act = menu.addAction(t("复制名字"))
        if menu.exec(table.viewport().mapToGlobal(pos)) is not act:
            return
        QGuiApplication.clipboard().setText(name)
        self.status.setText(f"已复制：{name}")

    def _list_failed(self, message: str) -> None:
        self.status.setText(message)
        QMessageBox.warning(self, "Python包管理", message)

    def _fill(self) -> None:
        self.table.setRowCount(0)
        for name, version in self._rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            installed_day = self._installed_day.get(name.lower(), "")
            latest = self._latest.get(name.lower(), "")
            latest_day = self._latest_day.get(name.lower(), "")
            self.table.setItem(row, 0, QTableWidgetItem(name))
            current = SortKeyItem(version)
            current.setData(SORT_ROLE, version)
            current_day = SortKeyItem(installed_day)
            current_day.setData(SORT_ROLE, installed_day)
            latest_cell = SortKeyItem(latest)
            latest_cell.setData(SORT_ROLE, latest)
            latest_day_cell = SortKeyItem(latest_day)
            latest_day_cell.setData(SORT_ROLE, latest_day)
            self.table.setItem(row, 1, current)
            self.table.setItem(row, 2, current_day)
            self.table.setItem(row, 3, latest_cell)
            self.table.setItem(row, 4, latest_day_cell)
            can_update = bool(latest) and latest != version and not is_pinned(name)
            for cell in (current, current_day, latest_cell, latest_day_cell):
                self._paint_behind(cell, can_update)
            update = QPushButton(t("更新"))
            remove = QPushButton(t("卸载"))
            self._paint_update_button(update, can_update)
            if is_pinned(name):
                update.setEnabled(False)
                remove.setEnabled(False)
                update.setToolTip("ComfyUI 钉死的包，不能在这里改")
                remove.setToolTip("ComfyUI 钉死的包，不能在这里改")
            elif latest and latest == version:
                update.setEnabled(False)
            update.clicked.connect(lambda _checked=False, package=name, button=update: self._update_one(package, button))
            remove.clicked.connect(lambda _checked=False, package=name: self._uninstall_one(package))
            self.table.setCellWidget(row, 5, update)
            self.table.setCellWidget(row, 6, remove)
        resort_table(self.table)
        self._apply_filter(self.filter_edit.text())

    def _start_latest(self) -> None:
        if self._latest_worker is not None and self._latest_worker.isRunning():
            self._latest_worker.requestInterruption()
        self._latest_worker = _LatestWorker(self._rows)
        self._latest_worker.one.connect(self._mark_latest)
        self._latest_worker.stopped.connect(self._latest_done)
        self._latest_worker.start()

    def _mark_latest(self, name: str, version: str, latest_day: str, installed_day: str) -> None:
        if not version:
            return
        self._latest[name.lower()] = version
        self._latest_day[name.lower()] = latest_day
        self._installed_day[name.lower()] = installed_day
        installed = next((current for package, current in self._rows if package.lower() == name.lower()), "")
        remember_package(self._python, name, installed, installed_day, version, latest_day)
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is None or item.text().lower() != name.lower():
                continue
            latest_cell = SortKeyItem(version)
            latest_cell.setData(SORT_ROLE, version)
            latest_day_cell = SortKeyItem(latest_day)
            latest_day_cell.setData(SORT_ROLE, latest_day)
            self.table.setItem(row, 3, latest_cell)
            self.table.setItem(row, 4, latest_day_cell)
            current = self.table.item(row, 1)
            current_day = self.table.item(row, 2)
            if current is not None:
                current.setText(installed)
                current.setData(SORT_ROLE, installed)
            if current_day is not None:
                current_day.setText(installed_day)
                current_day.setData(SORT_ROLE, installed_day)
            can_update = bool(installed) and installed != version and not is_pinned(name)
            for cell in (current, current_day, latest_cell, latest_day_cell):
                self._paint_behind(cell, can_update)
            button = self.table.cellWidget(row, 5)
            if isinstance(button, QPushButton) and not is_pinned(name):
                button.setEnabled(can_update)
                self._paint_update_button(button, can_update)
            return

    def _paint_behind(self, cell: QTableWidgetItem | None, behind: bool) -> None:
        if cell is not None and behind:
            cell.setForeground(QBrush(_YELLOW))

    def _paint_update_button(self, button: QPushButton, can_update: bool) -> None:
        button.setStyleSheet("color: #e6c200;" if can_update else "")

    def _check_updates(self) -> None:
        if not self._rows:
            return
        if self._latest_worker is not None and self._latest_worker.isRunning():
            return
        self.btn_check.setEnabled(False)
        self.status.setText(f"正在查询 {len(self._rows)} 个包的最新版本…")
        self._start_latest()

    def _latest_done(self) -> None:
        self.btn_check.setEnabled(True)
        self.status.setText(f"共 {len(self._rows)} 个包，{len(self._pending_updates())} 个可更新")

    def _apply_filter(self, text: str) -> None:
        key = text.strip().lower()
        for row in range(self.table.rowCount()):
            name = self.table.item(row, 0)
            self.table.setRowHidden(row, bool(key) and (name is None or key not in name.text().lower()))

    def _pending_updates(self) -> list[str]:
        found: list[str] = []
        for name, version in self._rows:
            latest = self._latest.get(name.lower(), "")
            if latest and latest != version and not is_pinned(name):
                found.append(name)
        return found

    def _update_all(self) -> None:
        if self._busy():
            QMessageBox.information(self, "一键更新", "正在安装或更新，请稍候。")
            return
        if self._latest_worker is not None and self._latest_worker.isRunning():
            QMessageBox.information(self, "一键更新", "正在检查更新，请稍候。")
            return
        if not self._latest:
            QMessageBox.information(self, "一键更新", "请先点「检查更新」。")
            return
        names = self._pending_updates()
        if not names:
            QMessageBox.information(self, "一键更新", "没有可更新的包。黄色的才需要更新。")
            return
        shown = "、".join(names[:12])
        more = f"\n…等共 {len(names)} 个" if len(names) > 12 else ""
        answer = QMessageBox.question(self, "一键更新", f"将更新这些包：\n{shown}{more}\n是否继续？")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.btn_update_all.setEnabled(False)
        self.bottom_bar.setRange(0, len(names))
        self.bottom_bar.setValue(0)
        self.bottom_bar.setVisible(True)
        self._batch = _BatchUpdateWorker(self._dir, names)
        self._batch.step.connect(self._batch_step)
        self._batch.finished_ok.connect(self._batch_done)
        self._batch.start()

    def _batch_step(self, index: int, total: int, name: str) -> None:
        self.bottom_bar.setValue(max(0, index - 1))
        self.status.setText(f"正在更新 {index}/{total} {name}…")

    def _batch_done(self, lines: list) -> None:
        self.btn_update_all.setEnabled(True)
        self.bottom_bar.setVisible(False)
        self.bottom_bar.setRange(0, 100)
        self.bottom_bar.setValue(0)
        text = "\n".join(str(line) for line in lines[:20]) or "没有更新"
        QMessageBox.information(self, "一键更新", text)
        self._reload()

    def _busy(self) -> bool:
        action_running = self._action is not None and self._action.isRunning()
        batch_running = self._batch is not None and self._batch.isRunning()
        return action_running or batch_running

    def _update_one(self, name: str, button: QPushButton) -> None:
        if not isinstance(button, QPushButton) or not button.isEnabled():
            return
        answer = QMessageBox.question(self, "更新", f"将把 {name} 更新到最新版。是否继续？")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._run_action("install", name, "")

    def _uninstall_one(self, name: str) -> None:
        answer = QMessageBox.question(self, "卸载", f"将从虚拟环境卸载 {name}。是否继续？")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._run_action("uninstall", name, "")

    def _search(self) -> None:
        if self._python is None:
            return
        name, selected = parse_requirement(self.search_edit.text())
        if not name:
            return
        if self._search_worker is not None and self._search_worker.isRunning():
            return
        self.btn_search.setEnabled(False)
        self.status.setText(f"正在查询 PyPI：{name}")
        self._search_worker = _SearchWorker(name, selected)
        self._search_worker.finished_ok.connect(self._search_ready)
        self._search_worker.finished_err.connect(self._search_failed)
        self._search_worker.start()

    def _search_ready(self, payload: object) -> None:
        self.btn_search.setEnabled(True)
        if not isinstance(payload, tuple) or len(payload) != 5:
            return
        project, summary, latest, rows, selected = payload
        self.search_table.setRowCount(0)
        self.search_table.insertRow(0)
        if not project:
            self.search_table.setItem(0, 0, QTableWidgetItem(self.search_edit.text().strip()))
            self.search_table.setItem(0, 1, QTableWidgetItem("没有找到"))
            self.search_table.setItem(0, 4, self._state_item("未找到"))
            self.status.setText("PyPI 上没有这个包")
            return
        self.search_table.setItem(0, 0, QTableWidgetItem(str(project)))
        desc = QTableWidgetItem(str(summary) or "（无简介）")
        desc.setToolTip(str(summary))
        self.search_table.setItem(0, 1, desc)
        combo = QComboBox()
        versions = rows if isinstance(rows, list) else []
        if not versions and latest:
            versions = [(str(latest), "")]
        for version, day in versions:
            label = f"{version}    {day}" if day else str(version)
            combo.addItem(label, str(version))
        wanted = str(selected or latest)
        index = combo.findData(wanted)
        if index >= 0:
            combo.setCurrentIndex(index)
        self.search_table.setCellWidget(0, 2, combo)
        button = QPushButton(t("安装"))
        button.setEnabled(not is_pinned(str(project)))
        button.clicked.connect(lambda _checked=False, package=str(project), box=combo: self._install_found(package, box))
        self.search_table.setCellWidget(0, 3, button)
        state = "已安装" if str(project).lower() in self._installed else "未安装"
        self.search_table.setItem(0, 4, self._state_item(state))
        self.status.setText(f"找到 {project}")

    def _search_failed(self, message: str) -> None:
        self.btn_search.setEnabled(True)
        self.status.setText(message)
        QMessageBox.warning(self, "Python包管理", message)

    def _install_found(self, name: str, combo: QComboBox) -> None:
        version = str(combo.currentData() or "")
        self._run_action("install", name, version, search_row=0)

    def _run_action(self, action: str, name: str, version: str, search_row: int | None = None) -> None:
        if self._busy():
            QMessageBox.information(self, "Python包管理", "正在安装或更新，请稍候。")
            return
        if is_pinned(name):
            QMessageBox.information(self, "Python包管理", f"{name} 是 ComfyUI 钉死的包，不能在这里改。")
            return
        verb = "卸载" if action == "uninstall" else "安装"
        self.status.setText(f"正在{verb} {name}…")
        self._show_bar(search_row)
        self._action = _ActionWorker(self._dir, action, name, version)
        self._action.progress.connect(self._set_bar)
        self._action.finished_ok.connect(lambda package, word=verb: self._action_ok(package, word))
        self._action.finished_err.connect(self._action_err)
        self._action.start()

    def _show_bar(self, search_row: int | None) -> None:
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(True)
        self._bar = bar
        self._bar_row = search_row
        if search_row is None or search_row >= self.search_table.rowCount():
            self.bottom_bar.setRange(0, 0)
            self.bottom_bar.setVisible(True)
            self._bar = self.bottom_bar
            return
        bar.setFixedWidth(max(1, int(self.search_table.columnWidth(4) * 0.95)))
        wrap = QWidget()
        row = QHBoxLayout(wrap)
        row.setContentsMargins(0, 2, 0, 2)
        row.addStretch(1)
        row.addWidget(bar)
        row.addStretch(1)
        self.search_table.takeItem(search_row, 4)
        self.search_table.removeCellWidget(search_row, 4)
        self.search_table.setCellWidget(search_row, 4, wrap)

    def _set_bar(self, value: int) -> None:
        bar = self._bar
        if bar is None:
            return
        try:
            if bar.maximum() != 100:
                bar.setRange(0, 100)
            bar.setValue(value)
        except RuntimeError:
            self._bar = None

    def _clear_bar(self, state: str) -> None:
        row = self._bar_row
        self._bar = None
        self._bar_row = None
        self.bottom_bar.setVisible(False)
        self.bottom_bar.setRange(0, 100)
        self.bottom_bar.setValue(0)
        if row is None or row < 0 or row >= self.search_table.rowCount():
            return
        self.search_table.removeCellWidget(row, 4)
        self.search_table.setItem(row, 4, self._state_item(state))

    def _action_ok(self, name: str, verb: str) -> None:
        self._clear_bar("已安装" if verb == "安装" else "未安装")
        self.status.setText(f"已{verb} {name}。完全重启 ComfyUI 后才会被节点用到。")
        self._reload()

    def _action_err(self, message: str) -> None:
        self._clear_bar("未安装")
        self.status.setText(message)
        QMessageBox.warning(self, "Python包管理", message)

    def _state_item(self, text: str) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return item

    def closeEvent(self, event) -> None:
        workers = (self._list_worker, self._latest_worker, self._search_worker, self._action, self._batch)
        for worker in workers:
            _detach_worker(worker)
        stop_package_work()
        for worker in workers:
            if worker is not None and worker.isRunning():
                worker.wait(2000)
        super().closeEvent(event)
