"""检查并更新 Comfy Desktop 管理的 ComfyUI 稳定版。"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..extensions.extension_manager import git_available
from ..models.folder_catalog import read_comfyui_version

_STABLE_TAG = re.compile(r"^refs/tags/v(\d+)\.(\d+)\.(\d+)(\^\{\})?$")
_GITHUB = "https://github.com/comfyanonymous/ComfyUI.git"
_proc_lock = threading.Lock()
_procs: list[subprocess.Popen] = []


def stop_comfy_processes() -> None:
    """停掉检查或更新 ComfyUI 时拉起的子进程。"""
    with _proc_lock:
        procs = list(_procs)
    for proc in procs:
        _kill_proc(proc)


def _track_proc(proc: subprocess.Popen) -> None:
    with _proc_lock:
        _procs.append(proc)


def _untrack_proc(proc: subprocess.Popen) -> None:
    with _proc_lock:
        _procs[:] = [item for item in _procs if item is not proc]


def _kill_proc(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if sys.platform.startswith("win"):
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return
    try:
        proc.kill()
    except OSError:
        return


@dataclass
class UpdateCheck:
    install_dir: str = ""
    local_version: str = ""
    local_commit: str = ""
    remote_version: str = ""
    remote_commit: str = ""
    update_available: bool = False
    error: str = ""


class CheckWorker(QThread):
    done = Signal(object)

    def run(self) -> None:
        self.done.emit(inspect_comfyui())


class UpdateWorker(QThread):
    progress = Signal(str)
    done = Signal(bool, str)

    def __init__(self, install_dir: str, version: str, commit: str) -> None:
        super().__init__()
        self._install_dir = install_dir
        self._version = version
        self._commit = commit

    def run(self) -> None:
        ok, message = update_to_tag(
            Path(self._install_dir),
            self._version,
            self._commit,
            self.progress.emit,
        )
        self.done.emit(ok, message)


def inspect_comfyui() -> UpdateCheck:
    root = find_code_root()
    if root is None:
        return UpdateCheck(error="未找到 Comfy Desktop 安装的 ComfyUI")
    if not git_available():
        return UpdateCheck(install_dir=str(root), error="没有找到 git，不能检查更新")
    local_version = read_comfyui_version(root)
    local_commit = _git_text(root, ["rev-parse", "HEAD"])
    url = _remote_url(root)
    code, out, err = _run(["git", "ls-remote", "--tags", url], timeout=40)
    if code != 0:
        return UpdateCheck(
            install_dir=str(root),
            local_version=local_version,
            local_commit=local_commit,
            error=err.strip() or "读不到远程稳定版标签",
        )
    tags = parse_stable_tags(out)
    if not tags:
        return UpdateCheck(
            install_dir=str(root),
            local_version=local_version,
            local_commit=local_commit,
            error="远程没有稳定版标签",
        )
    best = max(tags)
    remote_version, remote_commit = tags[best]
    return UpdateCheck(
        install_dir=str(root),
        local_version=local_version,
        local_commit=local_commit,
        remote_version=remote_version,
        remote_commit=remote_commit,
        update_available=is_newer(remote_version, local_version),
    )


def update_to_tag(root: Path, version: str, commit: str, progress) -> tuple[bool, str]:
    if not git_available():
        return False, "没有找到 git，不能更新"
    dirty = _git_text(root, ["status", "--porcelain", "-uno"])
    if dirty:
        return False, "ComfyUI 有未提交的修改，已停止更新"
    tag = f"v{version}"
    url = _remote_url(root)
    progress(f"正在获取稳定版 {tag}")
    code, _out, err = _run(
        ["git", "-C", str(root), "fetch", "--force", url, f"refs/tags/{tag}:refs/tags/{tag}"],
        timeout=180,
    )
    if code != 0:
        return False, err.strip() or f"获取 {tag} 失败"
    fetched = _git_text(root, ["rev-parse", f"refs/tags/{tag}^{{}}"]) or _git_text(
        root, ["rev-parse", f"refs/tags/{tag}"]
    )
    if commit and fetched and fetched != commit:
        return False, f"标签 {tag} 的提交与检查时不一致"
    progress(f"正在切换到 {tag}")
    code, _out, err = _run(["git", "-C", str(root), "checkout", "--detach", fetched or commit], timeout=60)
    if code != 0:
        return False, err.strip() or "切换版本失败"
    dep_error = _install_requirements(root, progress)
    current = read_comfyui_version(root) or version
    if dep_error:
        return False, f"代码已切换到 {current}，依赖安装失败：{dep_error}"
    return True, f"已更新到稳定版 {current}。请重新打开 Comfy Desktop。"


def find_code_root() -> Path | None:
    config = _desktop_config_dir() / "installations.json"
    if not config.is_file():
        return None
    try:
        rows = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(rows, list):
        return None
    for item in rows:
        if not isinstance(item, dict):
            continue
        if str(item.get("sourceId") or "") != "standalone":
            continue
        if str(item.get("status") or "installed") not in ("", "installed"):
            continue
        install = Path(str(item.get("installPath") or ""))
        found = _code_root_from(install)
        if found is not None:
            return found
    return None


def parse_stable_tags(text: str) -> dict[tuple[int, int, int], tuple[str, str]]:
    """稳定版 vX.Y.Z。带 alpha、beta、rc 的标签不收。有剥离提交时用剥离后的提交。"""
    plain: dict[tuple[int, int, int], str] = {}
    peeled: dict[tuple[int, int, int], str] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        sha, ref = parts[0], parts[1]
        match = _STABLE_TAG.match(ref)
        if not match:
            continue
        key = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if match.group(4):
            peeled[key] = sha
        else:
            plain[key] = sha
    found: dict[tuple[int, int, int], tuple[str, str]] = {}
    for key, sha in plain.items():
        commit = peeled.get(key, sha)
        found[key] = (_version_text(key), commit)
    for key, sha in peeled.items():
        if key not in found:
            found[key] = (_version_text(key), sha)
    return found


def is_newer(remote_version: str, local_version: str) -> bool:
    remote = _version_key(remote_version)
    local = _version_key(local_version)
    if remote is None:
        return False
    if local is None:
        return True
    return remote > local


def is_comfy_desktop_process(name: str) -> bool:
    base = Path(name.replace("\\", "/")).name
    if base.lower().endswith(".exe"):
        base = base[: -len(".exe")]
    base = base.lower()
    return base == "comfy desktop" or base.startswith("comfy desktop ")


def install_still_running(install_dir: Path) -> bool:
    names, commands = _process_snapshot()
    if any(is_comfy_desktop_process(name) for name in names):
        return True
    needle = os.path.normcase(str(install_dir))
    for command in commands:
        folded = os.path.normcase(command)
        if "python" in folded and needle and needle in folded:
            return True
    return False


def _code_root_from(install: Path) -> Path | None:
    if (install / "comfyui_version.py").is_file():
        return install
    nested = install / "ComfyUI"
    if (nested / "comfyui_version.py").is_file():
        return nested
    return None


def _desktop_config_dir() -> Path:
    if sys.platform.startswith("win"):
        root = os.environ.get("APPDATA", "")
        return Path(root) / "Comfy Desktop"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Comfy Desktop"
    return Path.home() / ".config" / "Comfy Desktop"


def _version_text(key: tuple[int, int, int]) -> str:
    return f"{key[0]}.{key[1]}.{key[2]}"


def _version_key(text: str) -> tuple[int, int, int] | None:
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", text or "")
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def _remote_url(root: Path) -> str:
    url = _git_text(root, ["remote", "get-url", "origin"])
    return url or _GITHUB


def _git_text(root: Path, args: list[str]) -> str:
    code, out, _err = _run(["git", "-C", str(root), *args], timeout=30)
    if code != 0:
        return ""
    return out.strip()


def _install_requirements(root: Path, progress) -> str:
    requirements = root / "requirements.txt"
    if not requirements.is_file():
        return ""
    python = _venv_python(root)
    uv = _find_uv(root)
    if python is None or uv is None:
        return "没有找到这份安装自带的 uv 或 .venv"
    extra_index, constraints = _torch_constraint(root.parent)
    progress("正在用自带的 uv 安装依赖，不更换 Python 和已钉死的 torch")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as handle:
        handle.write(constraints)
        constraint_path = handle.name
    command = [str(uv), "pip", "install", "--python", str(python), "-r", str(requirements)]
    if extra_index:
        command.extend(["--extra-index-url", extra_index])
    if constraints.strip():
        command.extend(["--constraint", constraint_path])
    try:
        code, _out, err = _run(command, timeout=600)
    finally:
        Path(constraint_path).unlink(missing_ok=True)
    if code != 0:
        tail = "\n".join(line for line in err.splitlines() if line.strip())[-800:]
        return tail or "uv 安装依赖失败"
    return ""


def _torch_constraint(install_parent: Path) -> tuple[str, str]:
    manifest_path = install_parent / "manifest.json"
    pins: list[str] = []
    extra_index = ""
    if manifest_path.is_file():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        if isinstance(data, dict):
            for package, key in (
                ("torch", "torch_version"),
                ("torchvision", "torchvision_version"),
                ("torchaudio", "torchaudio_version"),
            ):
                version = str(data.get(key) or "").strip()
                if version:
                    pins.append(f"{package}=={version}")
            for line in str(data.get("vendor_requirements_content") or "").splitlines():
                if "download.pytorch.org" in line:
                    extra_index = line.split()[-1]
    if not extra_index:
        for pin in pins:
            if "+cu" in pin:
                cuda = pin.rsplit("+cu", 1)[-1]
                extra_index = f"https://download.pytorch.org/whl/cu{cuda}"
                break
    text = "\n".join(pins)
    if text:
        text += "\n"
    return extra_index, text


DESKTOP_EXE_NAME = "Comfy Desktop.exe"


def desktop_exe(directory: str) -> Path:
    return Path(directory.strip()) / DESKTOP_EXE_NAME


def desktop_exe_dialog_start(current: str) -> str:
    """浏览时优先打开已经选对的目录，否则打开开始菜单里 Comfy Desktop 的目录。"""
    text = current.strip()
    if text and desktop_exe(text).is_file():
        return str(desktop_exe(text).parent)
    found = _start_menu_desktop_exe()
    if found:
        return str(found.parent)
    return text


def _start_menu_desktop_exe() -> Path | None:
    if not sys.platform.startswith("win"):
        return None
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return None
    shortcut = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Comfy Desktop.lnk"
    if not shortcut.is_file():
        return None
    try:
        data = shortcut.read_bytes()
    except OSError:
        return None
    needle = DESKTOP_EXE_NAME.encode("utf-16le")
    index = data.find(needle)
    if index < 0:
        return None
    start = index
    while start >= 2 and data[start - 2:start] != b"\x00\x00":
        start -= 2
    text = data[start:index + len(needle)].decode("utf-16le", errors="ignore").strip("\x00")
    path = Path(text)
    if path.is_file() and path.name == DESKTOP_EXE_NAME:
        return path
    return None


def launch_comfyui(directory: str) -> tuple[bool, str]:
    """运行该目录下的 Comfy Desktop.exe。不随本程序退出。"""
    if not str(directory).strip():
        return False, "请先在设置的路径管理里填写 ComfyUI 目录。这个目录必须是 Comfy Desktop.exe 所在目录。"
    exe = desktop_exe(directory)
    if not exe.is_file():
        return False, f"这个目录里没有 {DESKTOP_EXE_NAME}：{exe.parent}"
    command = [str(exe)]
    try:
        if sys.platform.startswith("win"):
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            breakaway = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
            try:
                subprocess.Popen(command, cwd=str(exe.parent), creationflags=flags | breakaway)
            except OSError:
                subprocess.Popen(command, cwd=str(exe.parent), creationflags=flags)
        else:
            subprocess.Popen(command, cwd=str(exe.parent), start_new_session=True)
    except OSError as exc:
        return False, str(exc)
    return True, f"已启动 {exe}"


def _venv_python(root: Path) -> Path | None:
    candidates = (
        root / ".venv" / "Scripts" / "python.exe",
        root / ".venv" / "bin" / "python",
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def _find_uv(root: Path) -> Path | None:
    parent = root.parent
    candidates = (
        parent / "standalone-env" / "uv.exe",
        parent / "standalone-env" / "uv",
        parent / "standalone-env" / "Scripts" / "uv.exe",
        parent / "standalone-env" / "bin" / "uv",
        root / ".venv" / "Scripts" / "uv.exe",
        root / ".venv" / "bin" / "uv",
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def _process_snapshot() -> tuple[list[str], list[str]]:
    if sys.platform.startswith("win"):
        return _windows_processes()
    return _unix_processes()


def _windows_processes() -> tuple[list[str], list[str]]:
    script = (
        "Get-CimInstance Win32_Process | "
        "Where-Object { $_.Name -match 'Comfy Desktop|python' } | "
        "ForEach-Object { $_.Name + \"`t\" + $_.CommandLine }"
    )
    code, out, _err = _run(["powershell", "-NoProfile", "-Command", script], timeout=40)
    names: list[str] = []
    commands: list[str] = []
    if code == 0:
        for line in out.splitlines():
            name, _, command = line.partition("\t")
            if name.strip():
                names.append(name.strip())
            if command.strip():
                commands.append(command.strip())
    if names:
        return names, commands
    code, out, _err = _run(["tasklist", "/FO", "CSV", "/NH"], timeout=20)
    if code != 0:
        return names, commands
    for line in out.splitlines():
        if not line.startswith('"'):
            continue
        names.append(line.split('","', 1)[0].strip('"'))
    return names, commands


def _unix_processes() -> tuple[list[str], list[str]]:
    code, names_out, _err = _run(["ps", "-ax", "-o", "comm="], timeout=15)
    names = [line.strip() for line in names_out.splitlines() if line.strip()] if code == 0 else []
    code, args_out, _err = _run(["ps", "-axww", "-o", "args="], timeout=15)
    commands = [line.strip() for line in args_out.splitlines() if line.strip()] if code == 0 else []
    return names, commands


def _run(args: list[str], timeout: int = 60) -> tuple[int, str, str]:
    flags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0
    try:
        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
        )
    except OSError as exc:
        return 1, "", str(exc)
    _track_proc(proc)
    try:
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_proc(proc)
            out, err = proc.communicate()
            return 1, out or "", err or "超时"
        return proc.returncode if proc.returncode is not None else 1, out or "", err or ""
    finally:
        _untrack_proc(proc)
