"""扩展管理：已安装列表、GitHub 搜索安装、切换提交。"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QProgressDialog,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..comfy_update.comfyui_update import launch_comfyui
from ..common.config import load_settings
from ..common.i18n import t
from ..common.table_sort import SORT_ROLE, SortKeyItem, enable_header_sort, resort_table
from .extension_manager import (
    ExtensionInfo,
    GitCommit,
    GithubRepo,
    checkout,
    clone_repo,
    custom_nodes_dir,
    GitStopped,
    extension_cache_ready,
    git_available,
    github_releases,
    github_repo_stars,
    list_folder_paths,
    load_extension_cache,
    load_switch_commits,
    normalize_github_url,
    upsert_extension_cache,
    read_extension,
    remote_commit,
    save_extension_cache,
    search_github,
    set_enabled,
    stop_git,
    uninstall,
    update_repo,
)

_YELLOW = QColor("#e6c200")
_SEARCH_INTERVAL = 3


class _ScanWorker(QThread):
    """只读还没有写进配置的扩展，不访问网络。每读完一个就交出去保存。"""

    one = Signal(object)

    def __init__(self, folders: list[Path]) -> None:
        super().__init__()
        self._folders = folders

    def run(self) -> None:
        for folder in self._folders:
            if self.isInterruptionRequested():
                return
            self.one.emit(read_extension(folder))


class _HistoryWorker(QThread):
    finished_ok = Signal(list)
    finished_err = Signal(str)

    def __init__(self, path: Path) -> None:
        super().__init__()
        self._path = path

    def run(self) -> None:
        try:
            self.finished_ok.emit(load_switch_commits(self._path))
        except RuntimeError as exc:
            self.finished_err.emit(str(exc))


class _RemoteWorker(QThread):
    one = Signal(str, str)

    def __init__(self, items: list[ExtensionInfo]) -> None:
        super().__init__()
        self._items = items

    def run(self) -> None:
        for item in self._items:
            if self.isInterruptionRequested():
                return
            if not item.is_git:
                continue
            sha = remote_commit(item.path)
            if not sha:
                continue
            self.one.emit(str(item.path), sha)


class _StarWorker(QThread):
    one = Signal(str, int)
    failed = Signal(str)
    stopped = Signal(bool)

    def __init__(self, items: list[ExtensionInfo]) -> None:
        super().__init__()
        self._items = items

    def run(self) -> None:
        for item in self._items:
            if self.isInterruptionRequested():
                self.stopped.emit(True)
                return
            try:
                count = github_repo_stars(item.remote)
            except RuntimeError as exc:
                self.failed.emit(str(exc))
                self.stopped.emit(True)
                return
            self.one.emit(str(item.path), -1 if count is None else count)
        self.stopped.emit(False)


class _SearchWorker(QThread):
    finished_ok = Signal(list)
    finished_err = Signal(str)

    def __init__(self, query: str) -> None:
        super().__init__()
        self._query = query

    def run(self) -> None:
        try:
            self.finished_ok.emit(search_github(self._query, should_stop=self.isInterruptionRequested))
        except RuntimeError as exc:
            self.finished_err.emit(str(exc))


class _CompareWorker(QThread):
    finished_ok = Signal(list)
    finished_err = Signal(str)

    def __init__(self, names: list[str]) -> None:
        super().__init__()
        self._names = names

    def run(self) -> None:
        found: list[GithubRepo | None] = []
        for name in self._names:
            if self.isInterruptionRequested():
                return
            try:
                repos = search_github(name, limit=10, should_stop=self.isInterruptionRequested)
            except RuntimeError as exc:
                self.finished_err.emit(str(exc))
                return
            ranked = _rank_repos(name, [item for item in repos if isinstance(item, GithubRepo)])
            found.append(ranked[0] if ranked else GithubRepo(name, "没有找到", "", 0))
        self.finished_ok.emit(found)


class _ReleaseWorker(QThread):
    finished_ok = Signal(list)
    finished_err = Signal(str)

    def __init__(self, full_name: str) -> None:
        super().__init__()
        self._full_name = full_name

    def run(self) -> None:
        try:
            self.finished_ok.emit(github_releases(self._full_name))
        except RuntimeError as exc:
            self.finished_err.emit(str(exc))


class _ReleaseCombo(QComboBox):
    """点开后读取 GitHub release。第一项是默认分支的最新提交。"""

    def __init__(self, full_name: str) -> None:
        super().__init__()
        self._full_name = full_name
        self._loaded = not full_name
        self._loading = False
        self._worker: _ReleaseWorker | None = None
        self.addItem("最新", "")
        self.setEnabled(bool(full_name))

    def showPopup(self) -> None:
        if self._loaded or self._loading or not self._full_name:
            super().showPopup()
            return
        self._loading = True
        self._worker = _ReleaseWorker(self._full_name)
        self._worker.finished_ok.connect(self._fill)
        self._worker.finished_err.connect(self._fail)
        self._worker.start()

    def _fill(self, rows: list) -> None:
        self.clear()
        self.addItem("最新", "")
        for item in rows:
            if not isinstance(item, tuple) or len(item) != 2:
                continue
            tag, day = str(item[0]), str(item[1])
            label = f"{tag}    {day}" if day else tag
            self.addItem(label, tag)
        self._loaded = True
        self._loading = False
        if self.isVisible():
            super().showPopup()

    def _fail(self, message: str) -> None:
        self._loaded = True
        self._loading = False
        self.setToolTip(message)
        if self.isVisible():
            super().showPopup()


class _CloneWorker(QThread):
    progress = Signal(int)
    finished_ok = Signal(str)
    finished_err = Signal(str)

    def __init__(self, url: str, root: Path, revision: str = "") -> None:
        super().__init__()
        self._url = url
        self._root = root
        self._revision = revision

    def run(self) -> None:
        try:
            dest = clone_repo(self._url, self._root, self.progress.emit)
            if self._revision:
                checkout(dest, self._revision)
            self.finished_ok.emit(dest.name)
        except GitStopped:
            return
        except (RuntimeError, FileExistsError, OSError) as exc:
            self.finished_err.emit(str(exc))


@dataclass
class _BatchRow:
    name: str
    repos: list[GithubRepo] = field(default_factory=list)
    error: str = ""


class _BatchSearchWorker(QThread):
    """按文件中的名字逐个搜索，并把当时的仓库地址一并带回。"""

    progress = Signal(int, int, str, str)
    one = Signal(int, object, str)

    def __init__(self, names: list[str]) -> None:
        super().__init__()
        self._names = names

    def run(self) -> None:
        stop_reason = ""
        total = len(self._names)
        for index, name in enumerate(self._names):
            if self.isInterruptionRequested():
                return
            self.progress.emit(index, total, name, "search")
            if stop_reason:
                self.one.emit(index, [], stop_reason)
                continue
            try:
                repos = search_github(name, limit=15, should_stop=self.isInterruptionRequested)
                self.one.emit(index, repos, "")
            except RuntimeError as exc:
                message = str(exc)
                self.one.emit(index, [], message)
                if "次数过多" in message:
                    stop_reason = message
            if index + 1 >= total or stop_reason:
                continue
            self.progress.emit(index, total, name, "wait")
            waited = 0.0
            while waited < _SEARCH_INTERVAL:
                if self.isInterruptionRequested():
                    return
                time.sleep(0.2)
                waited += 0.2


class _BatchCloneWorker(QThread):
    """只按已经记下的地址克隆，不再搜索。每装好一个就把记录交出去写入配置。"""

    progress = Signal(str)
    percent = Signal(int)
    one_installed = Signal(object)
    finished_done = Signal(object, object)

    def __init__(self, jobs: list[tuple[str, str]], root: Path) -> None:
        super().__init__()
        self._jobs = jobs
        self._root = root

    def run(self) -> None:
        installed: list[str] = []
        failed: list[tuple[str, str]] = []
        for name, url in self._jobs:
            if self.isInterruptionRequested():
                failed.append((name, "已取消"))
                continue
            self.progress.emit(f"正在安装 {name}")
            try:
                dest = clone_repo(url, self._root, self.percent.emit)
                info = read_extension(dest)
                upsert_extension_cache(self._root, info)
                installed.append(dest.name)
                self.one_installed.emit(info)
            except GitStopped:
                failed.append((name, "已取消"))
                break
            except (RuntimeError, FileExistsError, OSError) as exc:
                failed.append((name, str(exc)))
        self.finished_done.emit(installed, failed)


class _UpdateWorker(QThread):
    progress = Signal(str)
    finished_ok = Signal(list)

    def __init__(self, items: list[ExtensionInfo]) -> None:
        super().__init__()
        self._items = items

    def run(self) -> None:
        lines: list[str] = []
        for item in self._items:
            self.progress.emit(f"正在更新 {item.name}")
            try:
                update_repo(item.path)
                lines.append(f"{item.name}：已更新")
            except GitStopped:
                break
            except (RuntimeError, OSError) as exc:
                lines.append(f"{item.name}：{exc}")
        self.finished_ok.emit(lines)


class ExtensionDialog(QDialog):
    def __init__(self, comfyui_dir: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("插件管理"))
        self.resize(1360, 680)
        self._root = custom_nodes_dir(comfyui_dir)
        self._has_extension_config = extension_cache_ready(self._root)
        self._items: list[ExtensionInfo] = []
        self._scan_id = 0
        self._scan: _ScanWorker | None = None
        self._history: _HistoryWorker | None = None
        self._remote: _RemoteWorker | None = None
        self._stars: _StarWorker | None = None
        self._star_token = 0
        self._star_note = ""
        self._star_follow_all = True
        self._search_again = False
        self._search_token = 0
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(400)
        self._search_timer.timeout.connect(self._start_search)
        self._search: _SearchWorker | None = None
        self._compare: _CompareWorker | None = None
        self._compare_anchor: GithubRepo | None = None
        self._clone_worker: _CloneWorker | None = None
        self._update: _UpdateWorker | None = None
        self._batch_search: _BatchSearchWorker | None = None
        self._batch_clone: _BatchCloneWorker | None = None
        self._batch_progress_dlg: QProgressDialog | None = None
        self._batch_rows: list[_BatchRow] = []
        self._batch_skipped: list[tuple[str, str]] = []
        self._filling = False

        tip = QLabel(
            "启用、安装、更新或切换版本之后，要重启 ComfyUI 才会生效。"
            "没有配置文件时，打开窗口会检查并写入。已有配置则直接显示，点「检查更新」才重新查询并更新配置。"
            "版本号为黄色表示配置里的安装版本和服务器版本不一致。"
            "检查更新只处理当前列表里显示的扩展。正在检查时再点一次，会停掉剩下的，只查当前列表。"
            "一键更新处理全部可更新的扩展。每一行的切换版本、卸载只处理这一行。"
        )
        tip.setWordWrap(True)
        self.path_label = QLabel(f"{t('节点目录：')}{self._root}")
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self._active_bar: QProgressBar | None = None
        self._clone_row: int | None = None
        self._clone_mark = ""

        tabs = QTabWidget()
        tabs.addTab(self._build_installed(), t("已安装"))
        tabs.addTab(self._build_search(), t("安装新扩展"))

        layout = QVBoxLayout(self)
        layout.addWidget(self.path_label)
        layout.addWidget(tip)
        if not git_available():
            warn = QLabel("没有找到 git。列表仍可查看，安装、更新和切换版本不可用。")
            warn.setWordWrap(True)
            layout.addWidget(warn)
        layout.addWidget(tabs, stretch=1)
        layout.addWidget(self.status)

        if not self._root.is_dir():
            self.status.setText("上面的节点目录不存在。custom_nodes 应与 models 同级。")
        else:
            self._reload_local()

    def _build_installed(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        top = QHBoxLayout()
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText(t("搜索已安装插件…"))
        self.filter_edit.textChanged.connect(self._apply_filter)
        top.addWidget(self.filter_edit, stretch=1)
        btn_refresh = QPushButton(t("刷新列表"))
        btn_refresh.clicked.connect(self._reload_local)
        top.addWidget(btn_refresh)
        self.btn_check = QPushButton(t("检查更新"))
        self.btn_check.clicked.connect(self._check_updates)
        top.addWidget(self.btn_check)
        layout.addLayout(top)

        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels(
            [t("启用"), t("插件名"), t("远端地址"), t("当前分支"), "Star", t("版本 ID"), t("更新日期"), t("最新"), t("切换版本"), t("卸载")]
        )
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)
        _user_columns(self.table, {0: 52, 1: 220, 2: 280, 3: 90, 4: 100, 5: 100, 6: 170, 7: 72, 8: 88, 9: 64})
        star_header = self.table.horizontalHeader()
        star_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        star_header.resizeSection(4, 100)
        enable_header_sort(self.table, lambda: self._apply_filter(self.filter_edit.text()))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(lambda pos: self._copy_name_menu(self.table, pos, 1))
        self.table.itemChanged.connect(self._on_enabled_changed)
        layout.addWidget(self.table, stretch=1)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.btn_update_all = QPushButton(t("一键更新"))
        self.btn_update_all.clicked.connect(self._update_all)
        bottom.addWidget(self.btn_update_all)
        self.btn_launch = QPushButton(t("启动 ComfyUI"))
        self.btn_launch.clicked.connect(self._launch_comfyui)
        bottom.addWidget(self.btn_launch)
        layout.addLayout(bottom)
        return page

    def _build_search(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(t("在 GitHub 上搜索仓库名、说明或作者。只列出节点包，输入超过 1 个字母即开始"))
        self.search_edit.textChanged.connect(self._schedule_search)
        self.search_edit.returnPressed.connect(self._start_search)
        row.addWidget(self.search_edit, stretch=1)
        self.btn_search = QPushButton(t("搜索"))
        self.btn_search.clicked.connect(self._start_search)
        row.addWidget(self.btn_search)
        layout.addLayout(row)

        self.search_table = QTableWidget(0, 6)
        self.search_table.setHorizontalHeaderLabels([t("插件名"), t("简介"), "Star", t("版本"), t("安装"), t("状态")])
        self.search_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.search_table.verticalHeader().setVisible(False)
        self.search_table.setTextElideMode(Qt.TextElideMode.ElideNone)
        _user_columns(self.search_table, {0: 240, 1: 420, 2: 120, 3: 220, 4: 72, 5: 400})
        status_header = self.search_table.horizontalHeader()
        status_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        status_header.resizeSection(2, 120)
        status_header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        status_header.resizeSection(5, 400)
        enable_header_sort(self.search_table)
        self.search_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.search_table.customContextMenuRequested.connect(self._search_menu)
        layout.addWidget(self.search_table, stretch=1)

        url_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText(t("GitHub 仓库地址，例如 https://github.com/owner/repo"))
        url_row.addWidget(self.url_edit, stretch=1)
        self.btn_url = QPushButton(t("安装"))
        self.btn_url.clicked.connect(self._install_url)
        self.url_bar = _clone_bar()
        url_row.addWidget(self.btn_url)
        url_row.addWidget(self.url_bar)
        self.btn_batch = QPushButton(t("批量安装"))
        self.btn_batch.clicked.connect(self._batch_install)
        self.batch_bar = _clone_bar()
        url_row.addWidget(self.btn_batch)
        url_row.addWidget(self.batch_bar)
        layout.addLayout(url_row)
        return page

    def _reload_local(self) -> None:
        if self._remote and self._remote.isRunning():
            self._remote.requestInterruption()
        if self._scan and self._scan.isRunning():
            self._scan.requestInterruption()
        self._scan_id += 1
        scan = self._scan_id
        folders = list_folder_paths(self._root)
        saved = load_extension_cache(self._root)
        ready: list[ExtensionInfo] = []
        missing: list[Path] = []
        for folder in folders:
            item = saved.get(folder.name)
            if item is None:
                missing.append(folder)
                continue
            item.path = folder
            ready.append(item)
        self._items = ready
        self._fill_table()
        known = {folder.name for folder in folders}
        removed = [name for name in saved if name not in known]
        if not missing:
            if removed:
                self._store()
            self._check_if_no_config()
            return
        self.status.setText(f"配置里已有 {len(ready)} 个，还有 {len(missing)} 个要补进配置…")
        self._scan = _ScanWorker(missing)
        self._scan.one.connect(lambda item, token=scan: self._scan_one(token, item))
        self._scan.finished.connect(lambda token=scan: self._scan_finished(token))
        self._scan.start()

    def _scan_one(self, token: int, item: object) -> None:
        if token != self._scan_id or not isinstance(item, ExtensionInfo):
            return
        self._items = [old for old in self._items if old.path.name != item.path.name]
        self._items.append(item)
        self._items.sort(key=lambda row: row.name.lower())
        self._store()
        self._fill_table()

    def _scan_finished(self, token: int) -> None:
        if token != self._scan_id:
            return
        self._check_if_no_config()

    def _check_if_no_config(self) -> None:
        if self._has_extension_config:
            self.status.setText(self._cached_status())
            return
        self._has_extension_config = True
        self._check_updates()

    def _cached_status(self) -> str:
        pending = sum(1 for item in self._items if item.behind)
        return f"共 {len(self._items)} 个扩展，{pending} 个可更新。"

    def _store(self) -> None:
        save_extension_cache(self._root, self._items)

    def _replace_item(self, fresh: ExtensionInfo) -> None:
        old = next((item for item in self._items if item.name == fresh.name), None)
        if old is not None:
            if fresh.stars is None:
                fresh.stars = old.stars
            if not fresh.server_commit:
                fresh.server_commit = old.server_commit
            if fresh.server_commit and fresh.commit_full:
                fresh.behind = fresh.server_commit.lower() != fresh.commit_full.lower()
        self._items = [fresh if item.name == fresh.name else item for item in self._items]
        if all(item.name != fresh.name for item in self._items):
            self._items.append(fresh)
        self._items.sort(key=lambda item: item.name.lower())
        self._store()

    def _start_remote_check(self, scan: int, items: list[ExtensionInfo] | None = None) -> None:
        git_items = [item for item in (items if items is not None else self._items) if item.is_git]
        if not git_items:
            self.btn_check.setEnabled(True)
            self.status.setText(f"共 {len(self._items)} 个扩展")
            return
        if items is None:
            self.status.setText(f"已载入 {len(self._items)} 个扩展，正在比较远端版本…")
        self._remote = _RemoteWorker(git_items)
        self._remote.one.connect(lambda path, sha, token=scan: self._mark_behind_scan(token, path, sha))
        self._remote.finished.connect(lambda token=scan: self._remote_finished_scan(token))
        self._remote.start()

    def _fill_table(self) -> None:
        self._filling = True
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for item in self._items:
            row = self.table.rowCount()
            self.table.insertRow(row)
            mark = SortKeyItem()
            mark.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            mark.setCheckState(Qt.CheckState.Checked if item.enabled else Qt.CheckState.Unchecked)
            mark.setData(Qt.ItemDataRole.UserRole, str(item.path))
            self.table.setItem(row, 0, mark)
            self.table.setItem(row, 1, QTableWidgetItem(item.name))
            self.table.setItem(row, 2, QTableWidgetItem(item.remote))
            self.table.setItem(row, 3, QTableWidgetItem(item.branch))
            self.table.setItem(row, 4, self._star_item(item.stars))
            version = QTableWidgetItem(item.commit)
            self._paint_version(version, item.behind)
            self.table.setItem(row, 5, version)
            self.table.setItem(row, 6, QTableWidgetItem(item.updated))
            state = QTableWidgetItem(self._state_text(item))
            self._paint_version(state, item.behind)
            self.table.setItem(row, 7, state)
            if item.is_git:
                btn = QPushButton(t("切换版本"))
                btn.clicked.connect(lambda _checked=False, button=btn: self._switch_clicked(button))
                self.table.setCellWidget(row, 8, btn)
            remove = QPushButton(t("卸载"))
            remove.clicked.connect(lambda _checked=False, button=remove: self._uninstall_clicked(button))
            self.table.setCellWidget(row, 9, remove)
        self.table.blockSignals(False)
        self._filling = False
        resort_table(self.table)
        self._apply_filter(self.filter_edit.text())

    def _star_item(self, stars: int | None) -> SortKeyItem:
        known = stars is not None and stars >= 0
        cell = SortKeyItem(str(stars) if known else "")
        cell.setData(SORT_ROLE, stars if known else -1)
        cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        return cell

    def _start_star_fetch(self) -> None:
        self._star_follow_all = True
        self._refresh_stars(self._items, force=False)

    def _stop_listed_check(self) -> None:
        if self._remote is not None and self._remote.isRunning():
            self._remote.requestInterruption()
        if self._stars is not None and self._stars.isRunning():
            self._stars.requestInterruption()
        stop_git()

    def _refresh_stars(self, items: list[ExtensionInfo], *, force: bool) -> None:
        pending = [item for item in items if item.remote and (force or item.stars is None)]
        if not pending:
            return
        if self._stars is not None and self._stars.isRunning():
            if not force:
                return
            self._stars.requestInterruption()
        self._star_token += 1
        token = self._star_token
        self._stars = _StarWorker(pending)
        self._stars.one.connect(lambda path, count, mark=token: self._mark_stars(mark, path, count))
        self._stars.failed.connect(lambda message, mark=token: self._stars_failed(mark, message))
        self._stars.stopped.connect(lambda failed, mark=token: self._stars_done(mark, failed))
        self._stars.start()

    def _mark_stars(self, token: int, path: str, count: int) -> None:
        if token != self._star_token:
            return
        item = self._item_of(Path(path))
        if item is None:
            return
        if count < 0 and item.stars is not None and item.stars >= 0:
            return
        item.stars = count
        self._store()
        row = self._row_of(path)
        if row < 0:
            return
        self.table.setItem(row, 4, self._star_item(count))

    def _stars_failed(self, token: int, message: str) -> None:
        if token != self._star_token:
            return
        self._star_note = message
        if self._remote is not None and self._remote.isRunning():
            self.status.setText(f"正在检查更新… {message}")
            return
        self.status.setText(self._status_after_check(message))

    def _stars_done(self, token: int, failed: bool) -> None:
        if token != self._star_token:
            return
        self._store()
        if failed:
            return
        self._star_note = ""
        if self._star_follow_all and any(item.stars is None and item.remote for item in self._items):
            self._start_star_fetch()

    def _status_after_check(self, extra: str = "") -> str:
        behind = sum(1 for item in self._items if item.behind)
        text = f"共 {len(self._items)} 个扩展，{behind} 个可更新"
        if extra:
            text = f"{text}。{extra}"
        return text

    def _state_text(self, item: ExtensionInfo) -> str:
        if not item.is_git:
            return "不是 git 仓库"
        if item.behind is None:
            return ""
        return "可更新" if item.behind else "最新"

    def _paint_version(self, cell: QTableWidgetItem, behind: bool | None) -> None:
        if behind:
            cell.setForeground(QBrush(_YELLOW))

    def _apply_filter(self, text: str) -> None:
        key = text.strip().lower()
        for row in range(self.table.rowCount()):
            name = self.table.item(row, 1)
            shown = not key or (name is not None and key in name.text().lower())
            self.table.setRowHidden(row, not shown)

    def _visible_items(self) -> list[ExtensionInfo]:
        found: list[ExtensionInfo] = []
        for row in range(self.table.rowCount()):
            if self.table.isRowHidden(row):
                continue
            item = self._item_of(self._path_at(row))
            if item is not None:
                found.append(item)
        return found

    def _path_at(self, row: int) -> Path:
        if row < 0:
            return Path()
        mark = self.table.item(row, 0)
        return Path(str(mark.data(Qt.ItemDataRole.UserRole) or "")) if mark else Path()

    def closeEvent(self, event) -> None:
        for worker in (
            self._remote,
            self._stars,
            self._scan,
            self._history,
            self._search,
            self._compare,
            self._clone_worker,
            self._update,
            self._batch_search,
            self._batch_clone,
        ):
            if worker is not None and worker.isRunning():
                worker.requestInterruption()
                worker.wait(1500)
        super().closeEvent(event)

    def _row_of(self, path: str) -> int:
        for row in range(self.table.rowCount()):
            mark = self.table.item(row, 0)
            if mark and mark.data(Qt.ItemDataRole.UserRole) == path:
                return row
        return -1

    def _item_of(self, path: Path) -> ExtensionInfo | None:
        key = str(path)
        for item in self._items:
            if str(item.path) == key:
                return item
        return None

    def _mark_behind_scan(self, token: int, path: str, sha: str) -> None:
        if token != self._scan_id:
            return
        self._mark_behind(path, sha)

    def _remote_finished_scan(self, token: int) -> None:
        if token != self._scan_id:
            return
        self._remote_finished()

    def _mark_behind(self, path: str, sha: str) -> None:
        item = self._item_of(Path(path))
        if item is None:
            return
        item.server_commit = sha
        item.behind = bool(item.commit_full) and sha.lower() != item.commit_full.lower()
        self._store()
        behind = bool(item.behind)
        row = self._row_of(path)
        if row < 0:
            return
        version = self.table.item(row, 5)
        state = self.table.item(row, 7)
        if version is not None:
            self._paint_version(version, behind)
        if state is not None:
            state.setText("可更新" if behind else "最新")
            self._paint_version(state, behind)

    def _remote_finished(self) -> None:
        self.btn_check.setEnabled(True)
        self.status.setText(self._status_after_check(self._star_note))

    def _check_updates(self) -> None:
        targets = [item for item in self._visible_items() if item.is_git]
        if not targets:
            QMessageBox.information(self, "检查更新", "当前列表里没有可检查的 git 扩展。")
            return
        self._stop_listed_check()
        self.btn_check.setEnabled(False)
        self._star_note = ""
        self._star_follow_all = False
        self.status.setText(f"正在检查 {len(targets)} 个扩展，并同步 Star…")
        self._scan_id += 1
        self._start_remote_check(self._scan_id, targets)
        self._refresh_stars(targets, force=True)

    def _on_enabled_changed(self, changed: QTableWidgetItem) -> None:
        if self._filling or changed.column() != 0:
            return
        path = Path(str(changed.data(Qt.ItemDataRole.UserRole) or ""))
        enabled = changed.checkState() == Qt.CheckState.Checked
        try:
            dest = set_enabled(path, enabled)
        except (OSError, FileExistsError) as exc:
            QMessageBox.warning(self, "提示", str(exc))
            self._reload_local()
            return
        changed.setData(Qt.ItemDataRole.UserRole, str(dest))
        item = self._item_of(path)
        if item is not None:
            item.path = dest
            item.enabled = enabled
            self._store()
        self.status.setText(f"{'已启用' if enabled else '已停用'} {dest.name}。重启 ComfyUI 后生效。")

    def _switch_clicked(self, button: QPushButton) -> None:
        row = self._widget_row(self.table, 8, button)
        if row < 0:
            return
        self._open_versions(self._path_at(row))

    def _uninstall_clicked(self, button: QPushButton) -> None:
        row = self._widget_row(self.table, 9, button)
        item = self._item_of(self._path_at(row))
        if item is None:
            return
        self._uninstall_many([item])

    def _uninstall_many(self, targets: list[ExtensionInfo]) -> None:
        paths = [item.path for item in targets if item.path]
        if not paths:
            return
        if len(paths) == 1:
            text = f"将删除 {paths[0]}，文件不能恢复。是否继续？"
        else:
            names = "、".join(path.name for path in paths[:12])
            more = f"\n…等共 {len(paths)} 个" if len(paths) > 12 else ""
            text = f"将删除这些扩展，文件不能恢复：\n{names}{more}\n是否继续？"
        answer = QMessageBox.question(self, "卸载", text)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.status.setText("正在停止未完成的 git…")
        if self._remote is not None and self._remote.isRunning():
            self._remote.requestInterruption()
            self._remote.wait(3000)
        failed: list[str] = []
        removed: set[Path] = set()
        for target in paths:
            try:
                uninstall(target)
            except OSError as exc:
                failed.append(f"{target.name}：{exc}")
                continue
            removed.add(target)
        self._items = [
            item
            for item in self._items
            if item.path not in removed and item.name not in {path.name.removesuffix(".disabled") for path in removed}
        ]
        self._store()
        self._fill_table()
        if failed:
            QMessageBox.warning(self, "卸载失败", "\n".join(failed[:12]))
            return
        self.status.setText(f"已卸载 {len(removed)} 个扩展")

    def _open_versions(self, path: Path) -> None:
        if self._history and self._history.isRunning():
            return
        current = self._item_of(path)
        target = current.path if current is not None else path
        self._history_head = current.commit_full if current is not None else ""
        self._history_path = target
        self.status.setText("正在读取远端提交…")
        self._history = _HistoryWorker(target)
        self._history.finished_ok.connect(self._history_ok)
        self._history.finished_err.connect(self._history_err)
        self._history.start()

    def _history_ok(self, rows: list) -> None:
        commits_rows = [item for item in rows if isinstance(item, GitCommit)]
        dlg = _VersionDialog(self._history_path, commits_rows, self._history_head, self)
        if dlg.exec():
            self._replace_item(read_extension(self._history_path))
            self._fill_table()
            self._scan_id += 1
            self._start_remote_check(self._scan_id)

    def _history_err(self, message: str) -> None:
        self.status.setText(message)
        QMessageBox.warning(self, "提示", message)

    def _launch_comfyui(self) -> None:
        ok, message = launch_comfyui(load_settings().comfyui_launch_dir)
        if ok:
            self.status.setText(message)
            return
        QMessageBox.warning(self, t("启动 ComfyUI"), message)

    def _update_all(self) -> None:
        if self._update and self._update.isRunning():
            return
        targets = [item for item in self._items if item.behind and item.is_git]
        if not targets:
            QMessageBox.information(self, "提示", "没有可更新的扩展。黄色版本号才需要更新。")
            return
        names = "、".join(item.name for item in targets[:12])
        more = f"\n…等共 {len(targets)} 个" if len(targets) > 12 else ""
        answer = QMessageBox.question(self, "一键更新", f"将更新这些可更新的扩展：\n{names}{more}\n是否继续？")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.status.setText("正在停止未完成的 git…")
        if self._remote is not None and self._remote.isRunning():
            self._remote.requestInterruption()
            self._remote.wait(3000)
        self.btn_update_all.setEnabled(False)
        self._update = _UpdateWorker(targets)
        self._update.progress.connect(self.status.setText)
        self._update.finished_ok.connect(self._update_done)
        self._update.start()

    def _update_done(self, lines: list) -> None:
        self.btn_update_all.setEnabled(True)
        QMessageBox.information(self, "一键更新", "\n".join(lines[:20]))
        for item in list(self._items):
            if item.path.is_dir():
                fresh = read_extension(item.path)
                self._replace_item(fresh)
        self._fill_table()
        self._scan_id += 1
        self._start_remote_check(self._scan_id)

    def _schedule_search(self, text: str) -> None:
        self._search_timer.stop()
        if len(text.strip()) <= 1:
            self._search_token += 1
            self.search_table.setRowCount(0)
            return
        self._search_timer.start()

    def _start_search(self) -> None:
        self._search_timer.stop()
        query = self.search_edit.text().strip()
        if len(query) <= 1:
            return
        if self._search and self._search.isRunning():
            self._search.requestInterruption()
            self._search_again = True
            return
        self._search_again = False
        self._search_token += 1
        token = self._search_token
        self.btn_search.setEnabled(False)
        self.status.setText(f"正在搜索 GitHub，并确认是不是节点包：{query}")
        self._search = _SearchWorker(query)
        self._search.finished_ok.connect(lambda repos, mark=token: self._show_repos(repos, mark))
        self._search.finished_err.connect(lambda message, mark=token: self._search_failed(message, mark))
        self._search.start()

    def _show_repos(self, repos: list, token: int | None = None) -> None:
        if token is not None and token != self._search_token:
            return
        self.btn_search.setEnabled(True)
        if self._search_again:
            self._search_again = False
            self._start_search()
            return
        rows = [repo for repo in repos if isinstance(repo, GithubRepo)]
        self._fill_search_rows(rows, resort=True)
        count = self.search_table.rowCount()
        if count:
            self.status.setText(f"找到 {count} 个节点包。不是节点包的仓库没有显示。")
        else:
            self.status.setText("没有找到节点包。不是节点包的仓库没有显示。")

    def _fill_search_rows(self, repos: list[GithubRepo], *, resort: bool) -> None:
        self.search_table.setRowCount(0)
        installed = self._installed_repo_names()
        for repo in repos:
            self._append_search_row(repo, installed)
        if resort:
            resort_table(self.search_table)

    def _append_search_row(self, repo: GithubRepo, installed: set[str]) -> None:
        row = self.search_table.rowCount()
        self.search_table.insertRow(row)
        name = QTableWidgetItem(repo.full_name)
        name.setData(Qt.ItemDataRole.UserRole, repo.clone_url)
        self.search_table.setItem(row, 0, name)
        desc = QTableWidgetItem(repo.description or "（无简介）")
        desc.setToolTip(repo.description)
        self.search_table.setItem(row, 1, desc)
        stars = SortKeyItem("" if not repo.clone_url else str(repo.stars))
        stars.setData(SORT_ROLE, repo.stars if repo.clone_url else -1)
        stars.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.search_table.setItem(row, 2, stars)
        self.search_table.setCellWidget(row, 3, _ReleaseCombo(repo.full_name if repo.clone_url else ""))
        already = bool(repo.clone_url) and repo.full_name.lower() in installed
        btn = QPushButton(t("安装"))
        btn.setEnabled(bool(repo.clone_url) and not already)
        btn.setProperty("clone_url", repo.clone_url)
        btn.clicked.connect(lambda _checked=False, button=btn: self._install_search_row(button))
        self.search_table.setCellWidget(row, 4, btn)
        if not repo.clone_url:
            label = "未找到"
        else:
            label = "已安装" if already else "未安装"
        state = QTableWidgetItem(label)
        state.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.search_table.setItem(row, 5, state)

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

    def _search_menu(self, pos) -> None:
        index = self.search_table.indexAt(pos)
        if not index.isValid():
            return
        menu = QMenu(self)
        copy_act = None
        name_item = self.search_table.item(index.row(), 0)
        if index.column() == 0 and name_item is not None and name_item.text().strip():
            copy_act = menu.addAction(t("复制名字"))
        act = menu.addAction("对比")
        chosen = menu.exec(self.search_table.viewport().mapToGlobal(pos))
        if copy_act is not None and chosen is copy_act and name_item is not None:
            name = name_item.text().strip()
            QGuiApplication.clipboard().setText(name)
            self.status.setText(f"已复制：{name}")
            return
        if chosen is act:
            self._compare_from_row(index.row())

    def _repo_from_search_row(self, row: int) -> GithubRepo | None:
        name = self.search_table.item(row, 0)
        desc = self.search_table.item(row, 1)
        stars = self.search_table.item(row, 2)
        if name is None:
            return None
        count = stars.data(SORT_ROLE) if stars is not None else 0
        return GithubRepo(
            full_name=name.text(),
            description="" if desc is None or desc.text() == "（无简介）" else desc.text(),
            clone_url=str(name.data(Qt.ItemDataRole.UserRole) or ""),
            stars=count if isinstance(count, int) and count >= 0 else 0,
        )

    def _compare_from_row(self, row: int) -> None:
        anchor = self._repo_from_search_row(row)
        if anchor is None or not anchor.clone_url:
            return
        dialog = _CompareNamesDialog(self)
        if not dialog.exec():
            return
        names = dialog.names()
        if not names:
            QMessageBox.information(self, "对比", "请每行填写一个扩展名。")
            return
        if self._compare is not None and self._compare.isRunning():
            return
        self._compare_anchor = anchor
        self.status.setText(f"正在查找 {len(names)} 个对比扩展…")
        self._compare = _CompareWorker(names)
        self._compare.finished_ok.connect(self._compare_ready)
        self._compare.finished_err.connect(self._compare_failed)
        self._compare.start()

    def _compare_ready(self, found: list) -> None:
        anchor = self._compare_anchor
        if anchor is None:
            return
        rows = [anchor]
        seen = {anchor.full_name.lower()}
        for item in found:
            if not isinstance(item, GithubRepo):
                continue
            if item.clone_url and item.full_name.lower() in seen:
                continue
            seen.add(item.full_name.lower())
            rows.append(item)
        self._fill_search_rows(rows, resort=False)
        self.status.setText(f"对比 {self.search_table.rowCount()} 个扩展")

    def _compare_failed(self, message: str) -> None:
        self.status.setText(message)
        QMessageBox.warning(self, "对比", message)

    def _installed_repo_names(self) -> set[str]:
        """已安装扩展的 owner/仓库。只从本地记录的远端地址解析，不用搜索关键字。"""
        found: set[str] = set()
        for item in self._items:
            normalized = normalize_github_url(item.remote)
            if not normalized:
                continue
            name = normalized.removeprefix("https://github.com/").removesuffix(".git")
            if name:
                found.add(name.lower())
        return found

    def _search_failed(self, message: str, token: int | None = None) -> None:
        if token is not None and token != self._search_token:
            return
        self.btn_search.setEnabled(True)
        if self._search_again:
            self._search_again = False
            self._start_search()
            return
        self.status.setText(message)
        QMessageBox.warning(self, "搜索失败", message)

    def _install_url(self) -> None:
        self._clone_row = None
        self._clone(self.url_edit.text().strip(), self.url_bar)

    def _widget_row(self, table: QTableWidget, column: int, widget: QWidget) -> int:
        for row in range(table.rowCount()):
            if table.cellWidget(row, column) is widget:
                return row
        return -1

    def _install_search_row(self, button: QPushButton) -> None:
        row = self._widget_row(self.search_table, 4, button)
        if row < 0:
            return
        combo = self.search_table.cellWidget(row, 3)
        revision = str(combo.currentData() or "") if isinstance(combo, QComboBox) else ""
        self._clone_row_url(str(button.property("clone_url") or ""), row, revision)

    def _clone_search_row(self) -> int:
        url = self._clone_mark
        if not url:
            return -1
        for row in range(self.search_table.rowCount()):
            button = self.search_table.cellWidget(row, 4)
            if isinstance(button, QPushButton) and button.property("clone_url") == url:
                return row
        return -1

    def _clone_row_url(self, url: str, row: int, revision: str = "") -> None:
        if row < 0 or row >= self.search_table.rowCount():
            return
        if self._clone_worker and self._clone_worker.isRunning():
            QMessageBox.information(self, "提示", "正在安装，请稍候。")
            return
        bar = _clone_bar()
        bar.setFixedWidth(max(1, int(self.search_table.columnWidth(5) * 0.95)))
        wrap = QWidget()
        wrap_row = QHBoxLayout(wrap)
        wrap_row.setContentsMargins(0, 2, 0, 2)
        wrap_row.addStretch(1)
        wrap_row.addWidget(bar)
        wrap_row.addStretch(1)
        self.search_table.takeItem(row, 5)
        self.search_table.removeCellWidget(row, 5)
        self.search_table.setCellWidget(row, 5, wrap)
        self._clone_row = row
        self._clone_mark = url
        self._clone(url, bar, revision)

    def _clone(self, url: str, bar: QProgressBar, revision: str = "") -> None:
        if self._clone_worker and self._clone_worker.isRunning():
            QMessageBox.information(self, "提示", "正在安装，请稍候。")
            return
        if not url:
            return
        self.btn_url.setEnabled(False)
        self.status.setText("正在克隆…")
        self._show_clone_bar(bar)
        self._clone_worker = _CloneWorker(url, self._root, revision)
        self._clone_worker.progress.connect(self._clone_percent)
        self._clone_worker.finished_ok.connect(self._clone_ok)
        self._clone_worker.finished_err.connect(self._clone_err)
        self._clone_worker.start()

    def _show_clone_bar(self, bar: QProgressBar) -> None:
        self._hide_clone_bar()
        self._active_bar = bar
        bar.setRange(0, 0)
        bar.setVisible(True)

    def _clone_percent(self, value: int) -> None:
        bar = self._active_bar
        if bar is None:
            return
        try:
            if bar.maximum() != 100:
                bar.setRange(0, 100)
            bar.setValue(value)
        except RuntimeError:
            self._active_bar = None

    def _hide_clone_bar(self) -> None:
        bar = self._active_bar
        self._active_bar = None
        if bar is None:
            return
        try:
            bar.setVisible(False)
            bar.setRange(0, 100)
            bar.setValue(0)
        except RuntimeError:
            return

    def _clone_ok(self, name: str) -> None:
        self._mark_search_installed()
        self._hide_clone_bar()
        self.btn_url.setEnabled(True)
        dest = self._root / name
        if dest.is_dir():
            self._replace_item(read_extension(dest))
            self._fill_table()
        self.status.setText(f"已安装 {name}。重启 ComfyUI 后才会加载。")
        self._scan_id += 1
        self._start_remote_check(self._scan_id)

    def _mark_search_installed(self) -> None:
        row = self._clone_search_row()
        self._clone_row = None
        self._clone_mark = ""
        if row is None or row < 0 or row >= self.search_table.rowCount():
            return
        self._active_bar = None
        self.search_table.removeCellWidget(row, 5)
        done = QTableWidgetItem("已安装")
        done.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.search_table.setItem(row, 5, done)
        button = self.search_table.cellWidget(row, 4)
        if isinstance(button, QPushButton):
            button.setEnabled(False)

    def _clone_err(self, message: str) -> None:
        row = self._clone_search_row()
        self._clone_row = None
        self._clone_mark = ""
        self._active_bar = None
        if row is not None and 0 <= row < self.search_table.rowCount():
            self.search_table.removeCellWidget(row, 5)
            state = QTableWidgetItem("未安装")
            state.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.search_table.setItem(row, 5, state)
        self._hide_clone_bar()
        self.btn_url.setEnabled(True)
        self.status.setText(message)
        QMessageBox.warning(self, "安装失败", message)

    def _batch_install(self) -> None:
        if not git_available():
            QMessageBox.warning(self, "提示", "没有找到 git，不能安装扩展。")
            return
        if self._batch_busy() or (self._clone_worker is not None and self._clone_worker.isRunning()):
            QMessageBox.information(self, "提示", "正在安装或搜索，请稍候。")
            return
        path, _selected = QFileDialog.getOpenFileName(
            self,
            "选择扩展名单",
            "",
            "文本文件 (*.txt);;所有文件 (*.*)",
        )
        if not path:
            return
        try:
            names = _read_extension_names(Path(path))
        except OSError as exc:
            QMessageBox.warning(self, "无法读取文件", str(exc))
            return
        if not names:
            QMessageBox.information(self, "提示", "文件里没有扩展名。每行写一个。")
            return
        self._batch_rows = [_BatchRow(name) for name in names]
        self._batch_skipped = []
        self.btn_batch.setEnabled(False)
        self._open_batch_progress(len(names))
        self.status.setText(f"正在搜索 1/{len(names)}：{names[0]}")
        self._batch_search = _BatchSearchWorker(names)
        self._batch_search.progress.connect(self._batch_progress)
        self._batch_search.one.connect(self._batch_one)
        self._batch_search.finished.connect(self._batch_search_done)
        self._batch_search.start()

    def _open_batch_progress(self, total: int) -> None:
        dialog = QProgressDialog(f"0/{total} 准备搜索", "取消", 0, total, self)
        dialog.setWindowTitle("批量搜索")
        dialog.setMinimumWidth(460)
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.setValue(0)
        dialog.canceled.connect(self._cancel_batch_search)
        dialog.show()
        self._batch_progress_dlg = dialog

    def _cancel_batch_search(self) -> None:
        if self._batch_search is not None and self._batch_search.isRunning():
            self._batch_search.requestInterruption()

    def _close_batch_progress(self) -> None:
        dialog = self._batch_progress_dlg
        self._batch_progress_dlg = None
        if dialog is None:
            return
        try:
            dialog.canceled.disconnect(self._cancel_batch_search)
        except (RuntimeError, TypeError):
            pass
        dialog.close()

    def _batch_busy(self) -> bool:
        return any(
            worker is not None and worker.isRunning()
            for worker in (self._batch_search, self._batch_clone)
        )

    def _batch_progress(self, index: int, total: int, name: str, phase: str) -> None:
        done = index + 1
        text = f"{done}/{total} 正在搜索 {name}"
        self.status.setText(text)
        dialog = self._batch_progress_dlg
        if dialog is None:
            return
        dialog.setLabelText(text)
        dialog.setMaximum(total)
        dialog.setValue(index if phase == "search" else done)

    def _batch_one(self, index: int, repos: object, error: str) -> None:
        if index < 0 or index >= len(self._batch_rows):
            return
        row = self._batch_rows[index]
        found = [item for item in repos if isinstance(item, GithubRepo)] if isinstance(repos, list) else []
        row.repos = _rank_repos(row.name, found)
        row.error = error

    def _batch_search_done(self) -> None:
        self.btn_batch.setEnabled(True)
        canceled = self._batch_progress_dlg is not None and self._batch_progress_dlg.wasCanceled()
        self._close_batch_progress()
        worker = self._batch_search
        if canceled or (worker is not None and worker.isInterruptionRequested()):
            self.status.setText("已取消批量搜索")
            return
        if not self.isVisible() or not self._batch_rows:
            return
        dialog = _BatchPickDialog(self._batch_rows, self)
        if not dialog.exec():
            self.status.setText("已取消批量安装")
            return
        jobs, failed = dialog.choices()
        self._batch_skipped = failed
        if not jobs:
            self._show_batch_result(0, failed)
            return
        self.btn_batch.setEnabled(False)
        self.status.setText(f"正在安装 {jobs[0][0]}")
        self._batch_clone = _BatchCloneWorker(jobs, self._root)
        self._show_clone_bar(self.batch_bar)
        self._batch_clone.progress.connect(self._batch_clone_progress)
        self._batch_clone.percent.connect(self._clone_percent)
        self._batch_clone.one_installed.connect(self._batch_store_one)
        self._batch_clone.finished_done.connect(self._batch_clone_done)
        self._batch_clone.start()

    def _batch_clone_progress(self, text: str) -> None:
        self.status.setText(text)
        self._show_clone_bar(self.batch_bar)

    def _batch_store_one(self, item: object) -> None:
        if not isinstance(item, ExtensionInfo):
            return
        self._replace_item(item)
        self._fill_table()

    def _batch_clone_done(self, installed: object, failed: object) -> None:
        self._hide_clone_bar()
        self.btn_batch.setEnabled(True)
        names = [item for item in installed if isinstance(item, str)] if isinstance(installed, list) else []
        clone_failed = _pairs(failed)
        if names:
            self._fill_table()
            self._scan_id += 1
            self._start_remote_check(self._scan_id)
        self._show_batch_result(len(names), self._batch_skipped + clone_failed)

    def _show_batch_result(self, installed_count: int, failed: list[tuple[str, str]]) -> None:
        if not failed:
            self.status.setText(f"已安装 {installed_count} 个扩展。重启 ComfyUI 后才会加载。")
            return
        lines = [f"{name}：{reason}" for name, reason in failed]
        self.status.setText(f"已安装 {installed_count} 个，{len(failed)} 个无法安装。")
        _FailureDialog(installed_count, "\n".join(lines), self).exec()


def _clone_bar() -> QProgressBar:
    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setFixedWidth(78)
    bar.setTextVisible(True)
    bar.setVisible(False)
    return bar


def _user_columns(table: QTableWidget, widths: dict[int, int]) -> None:
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(False)
    for index, width in widths.items():
        header.resizeSection(index, width)


class _VersionDialog(QDialog):
    def __init__(self, path: Path, rows: list[GitCommit], head: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("版本切换")
        self.resize(1200, 520)
        self._path = path
        self._changed = False
        table = QTableWidget(len(rows), 4)
        table.setHorizontalHeaderLabels(["版本 ID", "更新内容", "日期", "当前"])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setTextElideMode(Qt.TextElideMode.ElideNone)
        table.verticalHeader().setVisible(False)
        _user_columns(table, {0: 110, 1: 760, 2: 190, 3: 80})
        enable_header_sort(table)
        for index, commit in enumerate(rows):
            table.setItem(index, 0, QTableWidgetItem(commit.short))
            table.setItem(index, 1, QTableWidgetItem(commit.subject))
            table.setItem(index, 2, QTableWidgetItem(commit.date))
            if commit.full == head:
                table.setItem(index, 3, QTableWidgetItem("当前"))
                continue
            btn = QPushButton(t("切换"))
            btn.clicked.connect(lambda _checked=False, rev=commit.full: self._switch(rev))
            table.setCellWidget(index, 3, btn)
        layout = QVBoxLayout(self)
        layout.addWidget(table, stretch=1)
        close = QPushButton(t("关闭"))
        close.clicked.connect(self._close)
        layout.addWidget(close)

    def _switch(self, revision: str) -> None:
        answer = QMessageBox.question(self, "切换版本", "切换后需要重启 ComfyUI。是否继续？")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            checkout(self._path, revision)
        except RuntimeError as exc:
            QMessageBox.warning(self, "切换失败", str(exc))
            return
        self._changed = True
        self.accept()

    def _close(self) -> None:
        if self._changed:
            self.accept()
        else:
            self.reject()


class _BatchPickDialog(QDialog):
    """左边是文件中的名字，右边是这次搜索到的仓库。地址存在下拉项里。"""

    def __init__(self, rows: list[_BatchRow], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("批量安装")
        self.resize(860, 520)
        self._rows = rows
        tip = QLabel("下拉框是按文件搜索时记下的仓库。确定后按所选地址安装，不再搜索。选“不安装”会跳过这一行。")
        tip.setWordWrap(True)
        self.table = QTableWidget(len(rows), 2)
        self.table.setHorizontalHeaderLabels(["扩展名", "安装为"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)
        _user_columns(self.table, {0: 260, 1: 540})
        enable_header_sort(self.table)
        for index, row in enumerate(rows):
            name = QTableWidgetItem(row.name)
            name.setData(Qt.ItemDataRole.UserRole, row.error)
            name.setData(Qt.ItemDataRole.UserRole + 1, bool(row.repos))
            self.table.setItem(index, 0, name)
            combo = QComboBox()
            combo.setMinimumWidth(480)
            if row.repos:
                for repo in row.repos:
                    combo.addItem(_repo_label(repo), repo.clone_url)
                    combo.setItemData(combo.count() - 1, repo.clone_url, Qt.ItemDataRole.UserRole)
                    tip_text = repo.description or repo.clone_url
                    combo.setItemData(combo.count() - 1, tip_text, Qt.ItemDataRole.ToolTipRole)
                combo.addItem("不安装", "")
                combo.setCurrentIndex(0)
            else:
                combo.addItem(row.error or "没有匹配的仓库", "")
                combo.setEnabled(False)
            self.table.setCellWidget(index, 1, combo)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        ok = QPushButton(t("确定导入"))
        ok.clicked.connect(self.accept)
        cancel = QPushButton(t("取消"))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(ok)
        buttons.addWidget(cancel)
        layout = QVBoxLayout(self)
        layout.addWidget(tip)
        layout.addWidget(self.table, stretch=1)
        layout.addLayout(buttons)

    def choices(self) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        jobs: list[tuple[str, str]] = []
        failed: list[tuple[str, str]] = []
        for index in range(self.table.rowCount()):
            name_item = self.table.item(index, 0)
            name = name_item.text() if name_item else ""
            had_repos = bool(name_item.data(Qt.ItemDataRole.UserRole + 1)) if name_item else False
            error = str(name_item.data(Qt.ItemDataRole.UserRole) or "") if name_item else ""
            combo = self.table.cellWidget(index, 1)
            url = ""
            if isinstance(combo, QComboBox):
                url = str(combo.currentData(Qt.ItemDataRole.UserRole) or "")
            if url:
                jobs.append((name, url))
                continue
            if had_repos:
                continue
            failed.append((name, error or "没有匹配的仓库"))
        return jobs, failed


class _FailureDialog(QDialog):
    def __init__(self, installed_count: int, text: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("无法安装的扩展")
        self.resize(640, 420)
        self._text = text
        title = QLabel(f"已安装 {installed_count} 个。下面这些没有装上，可以选中复制。")
        title.setWordWrap(True)
        edit = QPlainTextEdit(text)
        edit.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        edit.setReadOnly(True)
        copy_btn = QPushButton(t("复制全部"))
        copy_btn.clicked.connect(self._copy)
        close = QPushButton(t("关闭"))
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(copy_btn)
        buttons.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(edit, stretch=1)
        layout.addLayout(buttons)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self._text)


class _CompareNamesDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("对比")
        self.resize(480, 280)
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText("每行一个扩展名")
        tip = QLabel("确定后只保留右键的那一行，并按这些名字列出对比扩展。")
        tip.setWordWrap(True)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(tip)
        layout.addWidget(self.edit, stretch=1)
        layout.addWidget(buttons)

    def names(self) -> list[str]:
        names: list[str] = []
        seen: set[str] = set()
        for line in self.edit.toPlainText().splitlines():
            name = line.strip()
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            names.append(name)
        return names


def _read_extension_names(path: Path) -> list[str]:
    raw = path.read_bytes()
    text = ""
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if not text:
        text = raw.decode("utf-8", errors="replace")
    names: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        name = line.strip()
        if not name or name in seen:
            continue
        seen.add(name)
        names.append(name)
    return names


def _rank_repos(query: str, repos: list[GithubRepo]) -> list[GithubRepo]:
    ranked = list(repos)
    ranked.sort(key=lambda repo: _match_score(query, repo), reverse=True)
    return ranked


def _match_score(query: str, repo: GithubRepo) -> int:
    needle = query.strip().lower()
    repo_name = repo.full_name.rsplit("/", 1)[-1].lower()
    full_name = repo.full_name.lower()
    if not needle:
        return 0
    if repo_name == needle or full_name == needle:
        return 100
    if repo_name.endswith(needle) or needle.endswith(repo_name):
        return 80
    if needle in repo_name or repo_name in needle:
        return 60
    if needle in full_name:
        return 40
    if needle in repo.description.lower():
        return 20
    return 0


def _repo_label(repo: GithubRepo) -> str:
    desc = repo.description or "无简介"
    if len(desc) > 60:
        desc = desc[:60] + "…"
    return f"{repo.full_name}  {desc}"


def _pairs(value: object) -> list[tuple[str, str]]:
    if not isinstance(value, list):
        return []
    found: list[tuple[str, str]] = []
    for item in value:
        if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], str) and isinstance(item[1], str):
            found.append((item[0], item[1].replace("\n", " ")))
    return found
