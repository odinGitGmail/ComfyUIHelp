"""ComfyUI custom_nodes：列出、启用、git 安装与版本。"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..common.paths import comfyui_root, extensions_path

_DISABLED = ".disabled"
_PERCENT = re.compile(r"(\d+)%")
_git_lock = threading.Lock()
_git_procs: list[subprocess.Popen[bytes]] = []
_git_epoch = 0
_GITHUB_REPO = re.compile(
    r"^(?:https?://github\.com/|git@github\.com:)([^/\s:]+)/([^/\s#]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)


@dataclass
class ExtensionInfo:
    path: Path
    name: str
    enabled: bool
    remote: str
    branch: str
    commit: str
    commit_full: str
    updated: str
    is_git: bool
    behind: bool | None = None
    stars: int | None = None
    server_commit: str = ""


@dataclass
class GitCommit:
    full: str
    short: str
    subject: str
    date: str


@dataclass
class GithubRepo:
    full_name: str
    description: str
    clone_url: str
    stars: int = 0


def custom_nodes_dir(comfyui_dir: str) -> Path:
    """custom_nodes 在 ComfyUI 根目录下，与 models 同级。"""
    return comfyui_root(comfyui_dir) / "custom_nodes"


def git_available() -> bool:
    code, _, _ = _run(["git", "--version"], timeout=10)
    return code == 0


def list_folder_paths(root: Path) -> list[Path]:
    """只看目录名，不调用 git。"""
    if not root.is_dir():
        return []
    found: list[Path] = []
    for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir():
            continue
        if child.name.startswith(".") or child.name == "__pycache__":
            continue
        found.append(child)
    return found


def load_extension_cache(root: Path) -> dict[str, ExtensionInfo]:
    """按磁盘上的文件夹名取出已保存的记录。目录不一致或没有文件时为空。"""
    path = extensions_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    saved_root = str(data.get("nodes_dir") or "")
    if Path(saved_root) != Path(root):
        return {}
    found: dict[str, ExtensionInfo] = {}
    for item in data.get("extensions") or []:
        if not isinstance(item, dict):
            continue
        folder = str(item.get("folder") or "")
        if not folder:
            continue
        info = ExtensionInfo(
            path=root / folder,
            name=str(item.get("name") or folder),
            enabled=bool(item.get("enabled", True)),
            remote=str(item.get("remote") or ""),
            branch=str(item.get("branch") or ""),
            commit=str(item.get("commit") or ""),
            commit_full=str(item.get("commit_full") or ""),
            updated=str(item.get("updated") or ""),
            is_git=bool(item.get("is_git", False)),
            stars=_as_int(item.get("stars")) if item.get("stars") is not None else None,
            server_commit=str(item.get("server_commit") or ""),
        )
        if info.server_commit and info.commit_full:
            info.behind = info.server_commit.lower() != info.commit_full.lower()
        found[folder] = info
    return found


def upsert_extension_cache(root: Path, item: ExtensionInfo) -> None:
    """装好一个就写入配置，避免整批结束前关掉窗口把记录丢掉。"""
    current = load_extension_cache(root)
    current[item.path.name] = item
    save_extension_cache(root, list(current.values()))


def save_extension_cache(root: Path, items: list[ExtensionInfo]) -> None:
    path = extensions_path()
    payload = {
        "nodes_dir": str(root),
        "extensions": [
            {
                "folder": item.path.name,
                "name": item.name,
                "enabled": item.enabled,
                "remote": item.remote,
                "branch": item.branch,
                "commit": item.commit,
                "commit_full": item.commit_full,
                "updated": item.updated,
                "is_git": item.is_git,
                "stars": item.stars,
                "server_commit": item.server_commit,
            }
            for item in items
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_extension(path: Path) -> ExtensionInfo:
    return _read_one(path)


def list_extensions(root: Path) -> list[ExtensionInfo]:
    if not root.is_dir():
        return []
    found: list[ExtensionInfo] = []
    for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir():
            continue
        if child.name.startswith(".") or child.name == "__pycache__":
            continue
        found.append(_read_one(child))
    return found


def set_enabled(path: Path, enabled: bool) -> Path:
    """用文件夹名是否以 .disabled 结尾表示停用。返回改名后的路径。"""
    name = path.name
    if name.endswith(_DISABLED):
        base = path.parent / name[: -len(_DISABLED)]
        if enabled:
            if base.exists():
                raise FileExistsError(f"已有同名目录：{base.name}")
            path.rename(base)
            return base
        return path
    if enabled:
        return path
    dest = path.parent / f"{name}{_DISABLED}"
    if dest.exists():
        raise FileExistsError(f"已有同名目录：{dest.name}")
    path.rename(dest)
    return dest


class GitStopped(RuntimeError):
    """本程序主动停掉了正在进行的 git。"""


def stop_git(root: Path | None = None) -> None:
    """停掉本程序启动的 git。给出目录时，也停掉命令行里包含该目录的 git。"""
    global _git_epoch
    with _git_lock:
        _git_epoch += 1
        procs = [proc for proc in _git_procs if proc.poll() is None]
    for proc in procs:
        _kill_git_process(proc)
    if root is not None:
        _kill_git_command_lines(root)


def uninstall(path: Path) -> None:
    """删除扩展目录。git 文件常为只读，且 FETCH_HEAD 可能短暂被占用，需要重试。"""
    stop_git(path.parent)
    _remove_tree(path)


def _make_writable_and_retry(func, failed: str, exc_info) -> None:
    os.chmod(failed, stat.S_IWRITE)
    func(failed)


def _remove_tree(path: Path) -> None:
    if not path.exists():
        return
    last: OSError | None = None
    for _ in range(8):
        try:
            shutil.rmtree(path, onerror=_make_writable_and_retry)
            return
        except FileNotFoundError:
            return
        except OSError as exc:
            last = exc
            if getattr(exc, "winerror", None) not in (5, 32) and not isinstance(exc, PermissionError):
                raise
            time.sleep(0.4)
    if last is not None:
        raise last


def _own_git_repo(path: Path) -> bool:
    """目录自己有完整的 .git。半成品克隆会落到上层 ComfyUI 仓库，不能当成已安装。"""
    if not (path / ".git").exists():
        return False
    code, out, _err = _run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], timeout=15)
    if code != 0 or not out.strip():
        return False
    try:
        return Path(out.strip()).resolve() == path.resolve()
    except OSError:
        return False


def _discard_incomplete_clone(dest: Path) -> None:
    """清掉超时或中断留下的目录。只结束命令行里包含这个目录的 git。"""
    _kill_git_command_lines(dest)
    _remove_tree(dest)


def load_switch_commits(path: Path, limit: int = 40) -> list[GitCommit]:
    """先抓当前分支的远端提交，再列出来。这样比本地更新的记录会出现在表头。"""
    branch = _current_branch(path)
    if not branch:
        branch, _sha = _remote_head(path)
    code, _, err = _run(["git", "-C", str(path), "fetch", "origin", branch], timeout=120)
    if code != 0:
        raise RuntimeError(err.strip() or "读不到远端提交")
    return _log(path, f"origin/{branch}", limit)


def commits(path: Path, limit: int = 40) -> list[GitCommit]:
    return _log(path, "HEAD", limit)


def _log(path: Path, revision: str, limit: int) -> list[GitCommit]:
    code, out, err = _run(
        [
            "git",
            "-C",
            str(path),
            "log",
            revision,
            f"-n{limit}",
            "--date=iso",
            "--pretty=format:%H%x09%h%x09%s%x09%ad",
        ]
    )
    if code != 0:
        raise RuntimeError(err.strip() or "读不到提交记录")
    rows: list[GitCommit] = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        rows.append(GitCommit(full=parts[0], short=parts[1], subject=parts[2], date=parts[3][:19]))
    return rows


def checkout(path: Path, revision: str) -> None:
    code, _, err = _run(["git", "-C", str(path), "checkout", "--detach", revision])
    if code != 0:
        raise RuntimeError(err.strip() or "切换失败")


def update_repo(path: Path) -> str:
    stop_git(path.parent)
    branch = _current_branch(path)
    if not branch:
        branch, _sha = _remote_head(path)
    code, _, err = _run(["git", "-C", str(path), "fetch", "origin", branch], timeout=180)
    _raise_git(code, err, "fetch 失败")
    code, _, err = _run(["git", "-C", str(path), "checkout", branch])
    _raise_git(code, err, "无法切回分支，可能有未提交的修改")
    code, out, err = _run(["git", "-C", str(path), "merge", "--ff-only", f"origin/{branch}"])
    _raise_git(code, err, "不能快进，可能有本地修改")
    text = (out or err).strip()
    return text or "已更新"


def extension_cache_ready(root: Path) -> bool:
    """配置文件存在，且记录的是当前这个 custom_nodes。"""
    path = extensions_path()
    if not path.is_file():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(data, dict):
        return False
    return Path(str(data.get("nodes_dir") or "")) == Path(root)


def remote_commit(path: Path) -> str | None:
    """当前分支在远端的提交。网络失败返回 None。"""
    try:
        branch = _current_branch(path)
        if branch:
            return _remote_branch_sha(path, branch) or None
        _branch, sha = _remote_head(path)
    except (OSError, RuntimeError):
        return None
    return sha or None


def is_behind(path: Path, local_full: str) -> bool | None:
    """当前分支的远端提交和本地不同，才算可更新。网络失败返回 None。"""
    if not local_full:
        return None
    sha = remote_commit(path)
    if not sha:
        return None
    return sha.lower() != local_full.lower()


def clone_repo(url: str, root: Path, on_progress=None) -> Path:
    normalized = normalize_github_url(url)
    if not normalized:
        raise RuntimeError("只接受 GitHub 仓库地址，例如 https://github.com/owner/repo")
    root.mkdir(parents=True, exist_ok=True)
    name = normalized.rsplit("/", 1)[-1]
    if name.endswith(".git"):
        name = name[: -len(".git")]
    dest = root / name
    disabled = root / f"{name}{_DISABLED}"
    if disabled.exists():
        raise FileExistsError(f"custom_nodes 里已经有 {disabled.name}")
    if dest.exists():
        if _own_git_repo(dest):
            raise FileExistsError(f"custom_nodes 里已经有 {name}")
        _discard_incomplete_clone(dest)
    code, err = _run_progress(
        ["git", "clone", "--progress", normalized, str(dest)],
        on_progress,
        timeout=300,
    )
    if code != 0:
        _discard_incomplete_clone(dest)
        if _git_stopped_text(err):
            raise GitStopped("git 已停止")
        raise RuntimeError(err.strip() or "克隆失败")
    return dest


def normalize_github_url(text: str) -> str:
    raw = text.strip().strip('"')
    match = _GITHUB_REPO.match(raw)
    if not match:
        return ""
    owner, repo = match.group(1), match.group(2)
    return f"https://github.com/{owner}/{repo}.git"


def github_repo_stars(remote: str) -> int | None:
    """读取 GitHub 仓库的 Star 数。不是 GitHub 地址时返回 None。"""
    normalized = normalize_github_url(remote)
    if not normalized:
        return None
    full = normalized[:-4] if normalized.endswith(".git") else normalized
    name = full.removeprefix("https://github.com/").strip("/")
    if not name or "/" not in name:
        return None
    req = urllib.request.Request(
        f"https://api.github.com/repos/{name}",
        headers={
            "User-Agent": "ComfyUIHelp",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise RuntimeError("GitHub 次数过多，Star 请稍后再试") from exc
        return None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return _as_int(data.get("stargazers_count"))


def github_releases(full_name: str) -> list[tuple[str, str]]:
    """仓库的 release。(标签, 日期)，新的在前。没有 release 时为空。"""
    name = full_name.strip().strip("/")
    if name.count("/") != 1:
        return []
    req = urllib.request.Request(
        f"https://api.github.com/repos/{name}/releases?per_page=30",
        headers={
            "User-Agent": "ComfyUIHelp",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise RuntimeError("GitHub 次数过多，版本请稍后再试") from exc
        return []
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    found: list[tuple[str, str]] = []
    for item in data:
        if not isinstance(item, dict) or item.get("draft"):
            continue
        tag = str(item.get("tag_name") or "").strip()
        if not tag:
            continue
        found.append((tag, str(item.get("published_at") or "")[:10]))
    return found


_NODE_MARKERS = ("NODE_CLASS_MAPPINGS", "comfy_entrypoint")


def _init_py_is_node_pack(full_name: str, branch: str) -> bool:
    """读默认分支的 __init__.py。有节点标记才算节点包，不必 clone。"""
    if not full_name or not branch or "/" not in full_name:
        return False
    url = f"https://raw.githubusercontent.com/{full_name}/{branch}/__init__.py"
    req = urllib.request.Request(url, headers={"User-Agent": "ComfyUIHelp"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError:
        return False
    except (urllib.error.URLError, TimeoutError):
        return False
    return any(marker in text for marker in _NODE_MARKERS)


def search_github(query: str, limit: int = 20, should_stop=None) -> list[GithubRepo]:
    text = query.strip()
    if not text:
        return []
    q = urllib.parse.urlencode({"q": text, "per_page": str(limit), "sort": "stars", "order": "desc"})
    req = urllib.request.Request(
        f"https://api.github.com/search/repositories?{q}",
        headers={
            "User-Agent": "ComfyUIHelp",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise RuntimeError("GitHub 搜索次数过多，请稍后再试") from exc
        raise RuntimeError(f"GitHub 搜索失败：{exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"GitHub 搜索失败：{exc}") from exc
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    found: list[GithubRepo] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if should_stop is not None and should_stop():
            break
        full_name = str(item.get("full_name") or "")
        clone_url = str(item.get("clone_url") or "")
        branch = str(item.get("default_branch") or "")
        if not full_name or not clone_url:
            continue
        if not _init_py_is_node_pack(full_name, branch):
            continue
        found.append(
            GithubRepo(
                full_name=full_name,
                description=str(item.get("description") or "").strip(),
                clone_url=clone_url,
                stars=_as_int(item.get("stargazers_count")),
            )
        )
    return found


def _as_int(value: object) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return 0


def _read_one(path: Path) -> ExtensionInfo:
    enabled = not path.name.endswith(_DISABLED)
    name = path.name[: -len(_DISABLED)] if not enabled else path.name
    remote = branch = commit = commit_full = updated = ""
    is_git = False
    code, _, _ = _run(["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"], timeout=15)
    if code == 0:
        is_git = True
        remote = _git_out(path, ["remote", "get-url", "origin"])
        branch = _git_out(path, ["rev-parse", "--abbrev-ref", "HEAD"])
        if branch == "HEAD":
            branch = "（无分支）"
        commit_full = _git_out(path, ["rev-parse", "HEAD"])
        commit = _git_out(path, ["rev-parse", "--short", "HEAD"])
        updated = _git_out(path, ["log", "-1", "--date=iso", "--pretty=format:%ad"])[:19]
    return ExtensionInfo(
        path=path,
        name=name,
        enabled=enabled,
        remote=remote,
        branch=branch,
        commit=commit,
        commit_full=commit_full,
        updated=updated,
        is_git=is_git,
    )


def _current_branch(path: Path) -> str:
    name = _git_out(path, ["rev-parse", "--abbrev-ref", "HEAD"])
    if not name or name == "HEAD":
        return ""
    return name


def _remote_branch_sha(path: Path, branch: str) -> str:
    code, out, err = _run(
        ["git", "-C", str(path), "ls-remote", "origin", f"refs/heads/{branch}"],
        timeout=30,
    )
    if code != 0 or not out.strip():
        raise RuntimeError(err.strip() or f"远端没有分支 {branch}")
    return out.split()[0]


def _remote_head(path: Path) -> tuple[str, str]:
    code, out, err = _run(["git", "-C", str(path), "ls-remote", "--symref", "origin", "HEAD"], timeout=30)
    if code != 0:
        raise RuntimeError(err.strip() or "读不到远端")
    branch = ""
    sha = ""
    for line in out.splitlines():
        if line.startswith("ref:"):
            parts = line.split()
            if len(parts) >= 2:
                branch = parts[1].rsplit("/", 1)[-1]
        elif line.strip():
            sha = line.split()[0]
    if not branch or not sha:
        raise RuntimeError("远端没有默认分支")
    return branch, sha


def _git_out(path: Path, args: list[str]) -> str:
    code, out, _err = _run(["git", "-C", str(path), *args], timeout=20)
    if code != 0:
        return ""
    return out.strip()


def _run_progress(args: list[str], on_progress, timeout: int) -> tuple[int, str]:
    """读取 git 进度。进度行用回车刷新，所以按块读取并取出百分比。"""
    try:
        proc = _popen(args, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=False)
    except OSError as exc:
        return 1, str(exc)
    epoch = _register_git(proc)
    parts: list[str] = []
    pending: list[int] = []
    pending_lock = threading.Lock()

    def _read() -> None:
        assert proc.stderr is not None
        while True:
            chunk = proc.stderr.read(256)
            if not chunk:
                return
            text = chunk.decode("utf-8", errors="replace")
            parts.append(text)
            found = _PERCENT.findall(text)
            if found:
                with pending_lock:
                    pending.append(min(100, int(found[-1])))

    def _emit_pending() -> None:
        if on_progress is None:
            return
        with pending_lock:
            values = pending[:]
            pending.clear()
        for value in values:
            on_progress(value)

    reader = threading.Thread(target=_read, daemon=True)
    reader.start()
    try:
        deadline = time.monotonic() + timeout
        while proc.poll() is None:
            _emit_pending()
            if time.monotonic() >= deadline:
                _kill_git_process(proc)
                reader.join(2)
                return 1, "克隆超时"
            time.sleep(0.05)
        _emit_pending()
        reader.join(2)
        err = "".join(parts).strip()
        code = proc.returncode if proc.returncode is not None else 1
        if code != 0 and _epoch_moved(epoch):
            return 1, "git 已停止"
        return code, err
    finally:
        _unregister_git(proc)


def _run(args: list[str], timeout: int = 60) -> tuple[int, str, str]:
    try:
        proc = _popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError as exc:
        return 1, "", str(exc)
    epoch = _register_git(proc)
    try:
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_git_process(proc)
            out, err = proc.communicate()
            return 1, out or "", err or "超时"
        if proc.returncode not in (0, None) and _epoch_moved(epoch):
            return 1, out or "", "git 已停止"
        return proc.returncode, out, err
    finally:
        _unregister_git(proc)


def _popen(args: list[str], stdout, stderr, text: bool) -> subprocess.Popen:
    flags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0
    kwargs: dict = {
        "args": args,
        "stdout": stdout,
        "stderr": stderr,
        "creationflags": flags,
    }
    if text:
        kwargs["text"] = True
        kwargs["encoding"] = "utf-8"
        kwargs["errors"] = "replace"
    if not sys.platform.startswith("win"):
        kwargs["start_new_session"] = True
    return subprocess.Popen(**kwargs)


def _register_git(proc: subprocess.Popen) -> int:
    with _git_lock:
        _git_procs.append(proc)
        return _git_epoch


def _unregister_git(proc: subprocess.Popen) -> None:
    with _git_lock:
        _git_procs[:] = [item for item in _git_procs if item is not proc]


def _epoch_moved(epoch: int) -> bool:
    with _git_lock:
        return epoch != _git_epoch


def _kill_git_command_lines(root: Path) -> None:
    """窗口关掉之后，克隆进程已经不在记录里，只能按命令行里的目录认。"""
    needle = os.path.normcase(str(root))
    if not needle:
        return
    for pid, command in _git_command_lines():
        if needle in os.path.normcase(command):
            _kill_pid(pid)


def _git_command_lines() -> list[tuple[int, str]]:
    if sys.platform.startswith("win"):
        script = (
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -like 'git*' } | "
            "ForEach-Object { $_.ProcessId.ToString() + \"`t\" + $_.CommandLine }"
        )
        flags = subprocess.CREATE_NO_WINDOW
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=40,
                creationflags=flags,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        return _pid_commands(proc.stdout)
    try:
        proc = subprocess.run(
            ["ps", "-axww", "-o", "pid=,command="],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    found: list[tuple[int, str]] = []
    for pid, command in _pid_commands(proc.stdout):
        if "git" in os.path.basename(command).lower() or "git" in command.lower():
            found.append((pid, command))
    return found


def _pid_commands(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for line in text.splitlines():
        pid_text, sep, command = line.strip().partition("\t" if "\t" in line else " ")
        if not sep or not command.strip():
            continue
        try:
            found.append((int(pid_text.strip()), command.strip()))
        except ValueError:
            continue
    return found


def _kill_pid(pid: int) -> None:
    if pid <= 0:
        return
    if sys.platform.startswith("win"):
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        return


def _kill_git_process(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if sys.platform.startswith("win"):
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                proc.kill()
            except OSError:
                return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass


def _git_stopped_text(err: str) -> bool:
    return "git 已停止" in err


def _raise_git(code: int, err: str, fallback: str) -> None:
    if code == 0:
        return
    if _git_stopped_text(err):
        raise GitStopped("git 已停止")
    raise RuntimeError(err.strip() or fallback)
