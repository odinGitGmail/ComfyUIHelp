"""用 ComfyUI 自带的 .venv 安装、更新、卸载 pip 包。"""

from __future__ import annotations

import http.client
import json
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import quote

from ..comfy_update.comfyui_update import _find_uv, _torch_constraint, _venv_python
from ..common.paths import comfyui_root, packages_path

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")
PINNED = frozenset({"torch", "torchvision", "torchaudio"})

# 窗口关掉时递增，并立刻关掉还堵在网络或子进程里的那一次调用。
_work_lock = threading.Lock()
_work_generation = 0
_work_procs: list[subprocess.Popen] = []
_work_conns: list[http.client.HTTPConnection] = []


class PackageStopped(Exception):
    """包管理窗口已关闭，当前这次查询或安装被中断。"""


def current_work_generation() -> int:
    with _work_lock:
        return _work_generation


def stop_package_work() -> None:
    """停掉包管理正在进行的 PyPI 查询和 pip 子进程。"""
    global _work_generation
    with _work_lock:
        _work_generation += 1
        procs = list(_work_procs)
        conns = list(_work_conns)
    for conn in conns:
        _close_conn(conn)
    for proc in procs:
        _kill_proc(proc)


def _work_stopped(generation: int | None) -> bool:
    return generation is not None and generation != current_work_generation()


def _track_proc(proc: subprocess.Popen) -> None:
    with _work_lock:
        _work_procs.append(proc)


def _untrack_proc(proc: subprocess.Popen) -> None:
    with _work_lock:
        _work_procs[:] = [item for item in _work_procs if item is not proc]


def _track_conn(conn: http.client.HTTPConnection) -> None:
    with _work_lock:
        _work_conns.append(conn)


def _untrack_conn(conn: http.client.HTTPConnection) -> None:
    with _work_lock:
        _work_conns[:] = [item for item in _work_conns if item is not conn]


def _close_conn(conn: http.client.HTTPConnection) -> None:
    try:
        sock = getattr(conn, "sock", None)
        if sock is not None:
            sock.close()
    except OSError:
        pass
    try:
        conn.close()
    except OSError:
        pass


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


def package_key(name: str) -> str:
    return name.strip().lower().replace("_", "-")


def is_pinned(name: str) -> bool:
    return package_key(name) in PINNED


def venv_python(comfyui_dir: str) -> Path | None:
    return _venv_python(comfyui_root(comfyui_dir))


def load_package_latest(python: Path) -> dict[str, tuple[str, str, str, str]] | None:
    """配置里的版本和发布日期。没有这份配置，或不是当前这个 Python，返回 None。

    值为 (安装版本, 安装日期, 服务器版本, 服务器日期)。
    """
    path = packages_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or str(data.get("python") or "") != str(python):
        return None
    found: dict[str, tuple[str, str, str, str]] = {}
    packages = data.get("packages")
    if not isinstance(packages, dict):
        return found
    for name, item in packages.items():
        if not isinstance(item, dict):
            continue
        latest = str(item.get("latest") or "")
        if not latest:
            continue
        found[str(name).lower()] = (
            str(item.get("version") or ""),
            str(item.get("version_date") or ""),
            latest,
            str(item.get("latest_date") or ""),
        )
    return found


def remember_package(
    python: Path,
    name: str,
    version: str,
    version_date: str,
    latest: str,
    latest_date: str,
) -> None:
    """查到一个就写入。关掉窗口时，没查到的包保持原样。"""
    path = packages_path()
    data = _read_package_file(path)
    if str(data.get("python") or "") != str(python):
        data = {"python": str(python), "packages": {}}
    packages = data.setdefault("packages", {})
    if not isinstance(packages, dict):
        packages = {}
        data["packages"] = packages
    packages[name.lower()] = {
        "version": version,
        "version_date": version_date,
        "latest": latest,
        "latest_date": latest_date,
    }
    _write_package_file(path, data)


def sync_package_versions(python: Path, rows: list[tuple[str, str]]) -> None:
    """用本机已安装版本覆盖配置里的安装版本，不访问网络。"""
    path = packages_path()
    data = _read_package_file(path)
    if str(data.get("python") or "") != str(python):
        return
    packages = data.get("packages")
    if not isinstance(packages, dict):
        return
    for name, version in rows:
        item = packages.get(name.lower())
        if isinstance(item, dict):
            if str(item.get("version") or "") != version:
                item["version_date"] = ""
            item["version"] = version
    _write_package_file(path, data)


def _read_package_file(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_package_file(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_requirement(text: str) -> tuple[str, str]:
    """包名，以及 == 后面的版本。版本可以是空。"""
    raw = text.strip()
    if "==" in raw:
        name, version = raw.split("==", 1)
        return name.strip(), version.strip()
    return raw, ""


def _check_name(name: str) -> str:
    cleaned = name.strip()
    if not _NAME.fullmatch(cleaned) or is_pinned(cleaned):
        raise RuntimeError(f"不能安装这个包名：{name}")
    return cleaned


def list_installed(python: Path, generation: int | None = None) -> list[tuple[str, str]]:
    code, out, err = _run(
        [str(python), "-m", "pip", "list", "--format=json", "--disable-pip-version-check"],
        timeout=120,
        generation=generation,
    )
    if code != 0:
        raise RuntimeError(err.strip() or "读不到已安装的包")
    try:
        data = json.loads(out)
    except json.JSONDecodeError as exc:
        raise RuntimeError("pip list 的结果无法解析") from exc
    found: list[tuple[str, str]] = []
    if not isinstance(data, list):
        return found
    for item in data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if name:
            found.append((name, str(item.get("version") or "")))
    found.sort(key=lambda item: item[0].lower())
    return found


def pypi_info(name: str, generation: int | None = None) -> tuple[str, str, str, list[tuple[str, str]]]:
    """返回 (正规包名, 简介, 最新版本, [(版本, 日期)])。找不到包时包名为空。"""
    cleaned = name.strip()
    if not _NAME.fullmatch(cleaned):
        return "", "", "", []
    if _work_stopped(generation):
        raise PackageStopped()
    status, raw = _read_pypi(f"/pypi/{quote(cleaned)}/json", generation)
    if status == 404:
        return "", "", "", []
    if status != 200:
        raise RuntimeError(f"PyPI 查询失败：{status}")
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"PyPI 查询失败：{exc}") from exc
    if not isinstance(data, dict):
        return "", "", "", []
    info = data.get("info") if isinstance(data.get("info"), dict) else {}
    project = str(info.get("name") or cleaned)
    summary = str(info.get("summary") or "").strip()
    latest = str(info.get("version") or "")
    return project, summary, latest, _release_rows(data)


def latest_version(name: str) -> str:
    _project, _summary, latest, _rows = pypi_info(name)
    return latest


def install_package(
    comfyui_dir: str,
    name: str,
    version: str = "",
    on_progress=None,
    generation: int | None = None,
) -> None:
    spec_name = _check_name(name)
    spec = spec_name
    if version:
        picked = version.strip()
        if not picked or picked.startswith("-") or any(char.isspace() for char in picked):
            raise RuntimeError(f"版本号不正确：{version}")
        spec = f"{spec_name}=={picked}"
    _pip(comfyui_dir, ["install", spec], on_progress=on_progress, generation=generation)


def uninstall_package(comfyui_dir: str, name: str, on_progress=None, generation: int | None = None) -> None:
    spec_name = _check_name(name)
    _pip(comfyui_dir, ["uninstall", spec_name], uninstall=True, on_progress=on_progress, generation=generation)


def _pip(
    comfyui_dir: str,
    args: list[str],
    *,
    uninstall: bool = False,
    on_progress=None,
    generation: int | None = None,
) -> None:
    root = comfyui_root(comfyui_dir)
    python = _venv_python(root)
    if python is None:
        raise RuntimeError(f"找不到 ComfyUI 虚拟环境：{root / '.venv' / 'Scripts' / 'python.exe'}")
    uv = _find_uv(root)
    extra_index, constraints = _torch_constraint(root.parent)
    constraint_path = ""
    if constraints.strip():
        handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False)
        handle.write(constraints)
        handle.close()
        constraint_path = handle.name
    if uv is not None:
        command = [str(uv), "pip", *args, "--python", str(python)]
        if not uninstall and extra_index:
            command.extend(["--extra-index-url", extra_index])
        if constraint_path and not uninstall:
            command.extend(["--constraint", constraint_path])
    else:
        command = [str(python), "-m", "pip", *args, "--disable-pip-version-check"]
        if uninstall:
            command.append("-y")
        if constraint_path and not uninstall:
            command.extend(["-c", constraint_path])
    try:
        code, _out, err = _run(command, timeout=600, on_progress=on_progress, generation=generation)
    finally:
        if constraint_path:
            try:
                Path(constraint_path).unlink(missing_ok=True)
            except OSError:
                pass
    if code != 0:
        tail = "\n".join(line for line in err.splitlines() if line.strip())[-800:]
        raise RuntimeError(tail or "pip 执行失败")


def _release_rows(data: dict) -> list[tuple[str, str]]:
    releases = data.get("releases")
    rows: list[tuple[str, str]] = []
    if not isinstance(releases, dict):
        return rows
    for version, files in releases.items():
        if not isinstance(files, list) or not files:
            continue
        days: list[str] = []
        usable = False
        for item in files:
            if not isinstance(item, dict) or item.get("yanked"):
                continue
            usable = True
            uploaded = str(item.get("upload_time") or "")[:10]
            if uploaded:
                days.append(uploaded)
        if not usable:
            continue
        rows.append((str(version), max(days) if days else ""))
    rows.sort(key=lambda item: item[1], reverse=True)
    return rows


_PERCENT = re.compile(r"(\d{1,3})%")


def _read_pypi(path: str, generation: int | None) -> tuple[int, bytes]:
    conn = http.client.HTTPSConnection("pypi.org", timeout=20)
    _track_conn(conn)
    try:
        if _work_stopped(generation):
            raise PackageStopped()
        conn.request(
            "GET",
            path,
            headers={"User-Agent": "ComfyUIHelp", "Accept": "application/json"},
        )
        resp = conn.getresponse()
        body = resp.read()
        return resp.status, body
    except PackageStopped:
        raise
    except Exception as exc:
        if _work_stopped(generation):
            raise PackageStopped() from exc
        raise RuntimeError(f"PyPI 查询失败：{exc}") from exc
    finally:
        _untrack_conn(conn)
        _close_conn(conn)


def _run(
    command: list[str],
    timeout: int,
    on_progress=None,
    generation: int | None = None,
) -> tuple[int, str, str]:
    flags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0
    try:
        proc = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=False,
            creationflags=flags,
        )
    except OSError as exc:
        raise RuntimeError(str(exc)) from exc
    _track_proc(proc)
    parts: list[str] = []
    try:
        assert proc.stdout is not None
        while True:
            if _work_stopped(generation):
                _kill_proc(proc)
                raise PackageStopped()
            chunk = proc.stdout.read(256)
            if not chunk:
                break
            text = chunk.decode("utf-8", errors="replace")
            parts.append(text)
            found = _PERCENT.findall(text)
            if found and on_progress is not None:
                on_progress(min(100, int(found[-1])))
        if _work_stopped(generation):
            raise PackageStopped()
        code = proc.wait(timeout=timeout)
    except PackageStopped:
        raise
    except subprocess.TimeoutExpired as exc:
        _kill_proc(proc)
        raise RuntimeError("命令超时") from exc
    except Exception as exc:
        if _work_stopped(generation):
            raise PackageStopped() from exc
        raise
    finally:
        _untrack_proc(proc)
    output = "".join(parts)
    return code, output, output
