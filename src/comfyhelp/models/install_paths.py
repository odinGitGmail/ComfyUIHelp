"""改名路径解析。官方结构与 comfyHelp 分开处理。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .folder_catalog import FolderCatalog
from ..common.paths import models_dir

_CONFIG_NAMES = {"configs", "config"}


@dataclass
class ParsedPath:
    ok: bool
    model_type: str = ""
    mapped_name: str = ""
    full_relative: str = ""
    error: str = ""
    notes: list[str] = field(default_factory=list)
    architecture: str = ""


def split_relative(path: str) -> tuple[list[str] | None, str]:
    parts = [p for p in path.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts:
        return None, "修改名为空"
    if any(p == ".." for p in parts):
        return None, "修改名不能包含 .."
    return parts, ""


def internal_folder_names(comfyui_dir: str | Path) -> list[str]:
    root = models_dir(comfyui_dir)
    if not root.is_dir():
        return []
    return sorted(
        (p.name for p in root.iterdir() if p.is_dir() and p.name.lower() not in _CONFIG_NAMES),
        key=str.lower,
    )


def parse_leading_type(renamed: str, catalog: FolderCatalog) -> ParsedPath:
    """第一段是官方类型名（含旧名），后面是该类型目录里的相对路径。"""
    parts, err = split_relative(renamed)
    if parts is None:
        return ParsedPath(False, error=err)
    if len(parts) < 2:
        return ParsedPath(False, error="修改名要以官方类型名开头，例如 checkpoints/pony/xxx.safetensors")
    canon = catalog.canonical_of(parts[0])
    if canon is None:
        return ParsedPath(False, error=f"第一段不是官方类型名：{parts[0]}")
    notes: list[str] = []
    if parts[0] != canon:
        notes.append(f"类型名 {parts[0]} 已改写为 {canon}，文件将放入 {canon}/")
        parts[0] = canon
    mapped = "/".join(parts[1:])
    return ParsedPath(
        True,
        model_type=canon,
        mapped_name=mapped,
        full_relative="/".join(parts),
        notes=notes,
    )


def parse_comfyhelp_rename(
    renamed: str,
    catalog: FolderCatalog,
    comfyui_dir: str | Path,
) -> ParsedPath:
    """
    非 shared：必须是 架构名/官方类型名/后续路径。
    旧目录名写在类型那一段时，改写成现用目录名。
    """
    parts, err = split_relative(renamed)
    if parts is None:
        return ParsedPath(False, error=err)
    notes: list[str] = []
    official = {name.lower() for name in catalog.all_dir_names()}
    if not official:
        return ParsedPath(False, error="还没有从 folder_paths.py 读到官方目录，请先设置 models 目录并重启")

    if parts[0].lower() in official or catalog.canonical_of(parts[0]):
        return ParsedPath(
            False,
            error=f"第一段不能是官方类型名 {parts[0]}。comfyHelp 要以架构名或 shared 开头",
        )

    if parts[0].lower() == "shared":
        return _parse_shared(parts, catalog, comfyui_dir, notes)

    if len(parts) < 3:
        return ParsedPath(False, error="路径应为 架构名/官方类型名/文件名，例如 SDXL/checkpoints/pony/xxx.safetensors")

    canon = catalog.canonical_of(parts[1])
    if canon is None:
        later = next((part for part in parts[2:] if catalog.canonical_of(part)), "")
        if later:
            return ParsedPath(
                False,
                error=(
                    f"类型名必须紧挨架构名。{parts[0]}/{parts[1]}/{later}/... 不符合约定，"
                    f"应写成 {parts[0]}/{catalog.canonical_of(later) or later}/..."
                ),
            )
        return ParsedPath(False, error=f"第二段不是官方类型名：{parts[1]}")

    if parts[1] != canon:
        notes.append(f"类型名 {parts[1]} 已改写为 {canon}，文件将放入 {parts[0]}/{canon}/")
        parts[1] = canon
    mapped = "/".join(parts[2:])
    if not mapped:
        return ParsedPath(False, error=f"{canon} 后面没有文件名")
    collided = _collision(parts, catalog, comfyui_dir, shared_second=False)
    if collided:
        return ParsedPath(False, error=collided)
    return ParsedPath(
        True,
        model_type=canon,
        mapped_name=mapped,
        full_relative="/".join(parts),
        notes=notes,
        architecture=parts[0],
    )


def _parse_shared(
    parts: list[str],
    catalog: FolderCatalog,
    comfyui_dir: str | Path,
    notes: list[str],
) -> ParsedPath:
    if len(parts) < 3:
        return ParsedPath(False, error="shared 路径应为 shared/类型文件夹/文件名")
    canon = catalog.canonical_of(parts[1])
    if canon:
        if parts[1] != canon:
            notes.append(f"类型名 {parts[1]} 已改写为 {canon}，文件将放入 shared/{canon}/")
            parts[1] = canon
        model_type = canon
    else:
        internal = {name.lower(): name for name in internal_folder_names(comfyui_dir)}
        actual = internal.get(parts[1].lower())
        if not actual:
            return ParsedPath(
                False,
                full_relative="/".join(parts),
                error=f"内部 models 中没有文件夹 {parts[1]}。请先在内部 ComfyUI/models 下建好同名文件夹再重试",
            )
        parts[1] = actual
        model_type = actual
    mapped = "/".join(parts[2:])
    collided = _collision(parts, catalog, comfyui_dir, shared_second=True)
    if collided:
        return ParsedPath(False, error=collided)
    return ParsedPath(
        True,
        model_type=model_type,
        mapped_name=mapped,
        full_relative="/".join(parts),
        notes=notes,
    )


def _collision(
    parts: list[str],
    catalog: FolderCatalog,
    comfyui_dir: str | Path,
    *,
    shared_second: bool,
) -> str:
    official = {name.lower() for name in catalog.all_dir_names()}
    for index, part in enumerate(parts):
        if shared_second and index == 1:
            continue
        low = part.lower()
        if low in official or low == "shared":
            continue
        internal = {name.lower(): name for name in internal_folder_names(comfyui_dir)}
        actual = internal.get(low)
        if not actual:
            continue
        return (
            f"内部 models 里有自建目录 {actual}，它出现在修改名中，且不是 shared 的第二段。"
            f"这会把路径切错。请去掉或改名该内部目录，或修改这条路径。"
        )
    return ""
