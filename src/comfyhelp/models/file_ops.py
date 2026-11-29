"""下载目录查找与剪切到 models。"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .mapping import MapEntry
from ..common.paths import models_dir


@dataclass
class MoveResult:
    ok: bool
    entry: MapEntry
    message: str
    source: Path | None = None
    destination: Path | None = None


def cut_rename_one(
    download_dir: Path,
    comfyui_dir: Path,
    entry: MapEntry,
) -> MoveResult:
    """按原名在下载目录查找文件，剪切到 models/<type>/<renamed>。"""
    original = entry.original.strip()
    renamed = entry.renamed.strip().replace("\\", "/")
    if not original or not renamed:
        return MoveResult(False, entry, "原名或改名为空")

    source = download_dir / original
    if not source.is_file():
        return MoveResult(False, entry, f"下载目录未找到文件：{original}", source=source)

    # 防止改名跳出类型目录
    dest = (models_dir(comfyui_dir) / entry.type / renamed).resolve()
    type_root = (models_dir(comfyui_dir) / entry.type).resolve()
    try:
        dest.relative_to(type_root)
    except ValueError:
        return MoveResult(False, entry, "改名路径非法（超出类型目录）")

    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            return MoveResult(
                False,
                entry,
                f"目标已存在：{dest}",
                source=source,
                destination=dest,
            )
        shutil.move(str(source), str(dest))
    except OSError as exc:
        return MoveResult(False, entry, f"移动失败：{exc}", source=source, destination=dest)

    return MoveResult(True, entry, "完成", source=source, destination=dest)


def cut_to_destination(
    download_dir: Path,
    dest: Path,
    root: Path,
    entry: MapEntry,
) -> MoveResult:
    """按原名从下载目录剪切到 dest。dest 必须位于 root 之内。"""
    original = entry.original.strip()
    if not original:
        return MoveResult(False, entry, "原名为空")
    source = download_dir / original
    if not source.is_file():
        return MoveResult(False, entry, f"下载目录未找到文件：{original}", source=source)

    try:
        dest_resolved = dest.resolve()
        root_resolved = root.resolve()
        dest_resolved.relative_to(root_resolved)
    except ValueError:
        return MoveResult(False, entry, "目标路径超出所选根目录", source=source, destination=dest)

    if dest_resolved.exists():
        return MoveResult(False, entry, f"目标已存在：{dest_resolved}", source=source, destination=dest_resolved)

    try:
        dest_resolved.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(dest_resolved))
    except OSError as exc:
        return MoveResult(False, entry, f"移动失败：{exc}", source=source, destination=dest_resolved)
    return MoveResult(True, entry, "完成", source=source, destination=dest_resolved)


def move_existing_file(source: Path, dest: Path, root: Path, entry: MapEntry) -> MoveResult:
    """把已经在磁盘上的文件剪切到 dest。dest 必须位于 root 之内。"""
    if not source.is_file():
        return MoveResult(False, entry, f"内部未找到文件：{source}", source=source)
    try:
        dest_resolved = dest.resolve()
        root_resolved = root.resolve()
        dest_resolved.relative_to(root_resolved)
    except ValueError:
        return MoveResult(False, entry, "目标路径超出所选根目录", source=source, destination=dest)
    if dest_resolved.exists():
        return MoveResult(False, entry, f"目标已存在：{dest_resolved}", source=source, destination=dest_resolved)
    try:
        dest_resolved.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(dest_resolved))
    except OSError as exc:
        return MoveResult(False, entry, f"移动失败：{exc}", source=source, destination=dest_resolved)
    return MoveResult(True, entry, "完成", source=source, destination=dest_resolved)


def cut_rename_all(
    download_dir: str | Path,
    comfyui_dir: str | Path,
    entries: list[MapEntry],
) -> list[MoveResult]:
    download = Path(download_dir)
    comfy = Path(comfyui_dir)
    return [cut_rename_one(download, comfy, e) for e in entries]


def open_in_file_manager(path: str | Path) -> None:
    """打开目录或选中文件所在位置。"""
    import os
    import subprocess
    import sys

    target = Path(path)
    if target.is_file():
        folder = target.parent
    else:
        folder = target
    folder.mkdir(parents=True, exist_ok=True)

    if sys.platform.startswith("win"):
        os.startfile(str(folder))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])
