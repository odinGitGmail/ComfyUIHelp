"""官方目录结构、补齐，以及 extra_model_paths.yaml 中本工具负责的那一段。"""

from __future__ import annotations

import os
from pathlib import Path

from .folder_catalog import FolderCatalog, read_comfyui_version, read_folder_catalog
from .local_store import LibraryRecord, LocalState, norm_dir, save_local
from ..common.paths import comfyui_root

_YAML_BEGIN = "# --- comfyuihelp begin ---"
_YAML_END = "# --- comfyuihelp end ---"


def catalog_from_state(state: LocalState) -> FolderCatalog:
    return FolderCatalog(folders=dict(state.model_folders), alias=dict(state.folder_alias))


def refresh_catalog(comfyui_dir: str, state: LocalState) -> tuple[FolderCatalog, list[str]]:
    """启动或保存设置时重读 folder_paths.py。有变化就写回 local.json。"""
    logs: list[str] = []
    if not str(comfyui_dir).strip():
        return catalog_from_state(state), logs
    parsed = read_folder_catalog(comfyui_dir)
    if parsed is None:
        logs.append("未读到 folder_paths.py，继续使用 local.json 里已有的目录记录")
        return catalog_from_state(state), logs
    version = read_comfyui_version(comfyui_dir)
    root = str(comfyui_root(comfyui_dir))
    changed = (
        norm_dir(state.comfyui_dir) != norm_dir(comfyui_dir)
        or norm_dir(state.comfyui_root) != norm_dir(root)
        or state.comfyui_version != version
        or state.model_folders != parsed.folders
        or state.folder_alias != parsed.alias
    )
    state.comfyui_dir = comfyui_dir
    state.comfyui_root = root
    state.comfyui_version = version
    state.model_folders = parsed.folders
    state.folder_alias = parsed.alias
    if changed:
        version_text = version or "未知版本"
        logs.append(f"已按 ComfyUI {version_text} 的 folder_paths.py 更新模型目录记录")
    return parsed, logs


def create_official_dirs(parent: Path, names: list[str]) -> list[str]:
    """在 parent 下补上缺少的现用官方目录。返回新建的目录名。"""
    created: list[str] = []
    parent.mkdir(parents=True, exist_ok=True)
    for name in names:
        dest = parent / name
        if dest.exists():
            continue
        dest.mkdir(parents=True, exist_ok=True)
        created.append(name)
    return created


def fill_existing_structures(state: LocalState, catalog: FolderCatalog) -> list[str]:
    """已有官方类型子目录的位置，补上缺少的现用目录。不碰 shared，不改内部 models。"""
    logs: list[str] = []
    names = catalog.canonical_names()
    if not names:
        return logs
    official = {item.lower() for item in catalog.all_dir_names()}
    for lib in state.libraries:
        root = Path(lib.path)
        if not root.is_dir():
            continue
        if lib.structure == "standard":
            if _has_official_child(root, official):
                created = create_official_dirs(root, names)
                if created:
                    logs.append(f"{lib.path} 补齐官方目录结构：{'、'.join(created)}")
            continue
        for child in _subdirs(root):
            if child.name.lower() == "shared" or child.name.lower() in official:
                continue
            if not _has_official_child(child, official):
                continue
            created = create_official_dirs(child, names)
            if created:
                logs.append(f"{child} 补齐官方目录结构：{'、'.join(created)}")
    return logs


def ensure_standard_structure(lib: LibraryRecord, catalog: FolderCatalog) -> list[str]:
    created = create_official_dirs(Path(lib.path), catalog.canonical_names())
    if not created:
        return []
    return [f"已在 {lib.path} 建立官方目录结构：{'、'.join(created)}"]


def ensure_architecture_structure(lib: LibraryRecord, architecture: str, catalog: FolderCatalog) -> list[str]:
    created = create_official_dirs(Path(lib.path) / architecture, catalog.canonical_names())
    if not created:
        return []
    return [f"已在 {lib.path}\\{architecture} 建立官方目录结构：{'、'.join(created)}"]


def write_extra_model_paths(comfyui_dir: str, state: LocalState, catalog: FolderCatalog) -> bool:
    """只替换标记之间的内容。返回文件是否有变化。"""
    if not str(comfyui_dir).strip():
        return False
    if not state.libraries:
        target = comfyui_root(comfyui_dir) / "extra_model_paths.yaml"
        try:
            previous = target.read_text(encoding="utf-8") if target.is_file() else ""
        except OSError:
            previous = ""
        if _YAML_BEGIN not in previous:
            return False
    target = comfyui_root(comfyui_dir) / "extra_model_paths.yaml"
    block = _render_block(state, catalog)
    previous = ""
    if target.is_file():
        try:
            previous = target.read_text(encoding="utf-8")
        except OSError:
            previous = ""
    updated = _splice(previous, block)
    if updated == previous:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(updated, encoding="utf-8")
    return True


def sync_libraries(comfyui_dir: str, state: LocalState) -> list[str]:
    """重读目录记录、补齐，并在需要时写 yaml。不指定 ComfyUI 的下载目录。"""
    state.download_path = ""
    state.download_architecture = ""
    catalog, logs = refresh_catalog(comfyui_dir, state)
    logs.extend(fill_existing_structures(state, catalog))
    changed = write_extra_model_paths(comfyui_dir, state, catalog)
    save_local(state)
    if changed:
        logs.append("已更新 extra_model_paths.yaml，重启 ComfyUI 后才会重新挂载")
    return logs


def _has_official_child(parent: Path, official_lower: set[str]) -> bool:
    return any(child.name.lower() in official_lower for child in _subdirs(parent))


def _subdirs(parent: Path) -> list[Path]:
    if not parent.is_dir():
        return []
    return sorted((p for p in parent.iterdir() if p.is_dir()), key=lambda p: p.name.lower())


def _mounted(lib: LibraryRecord, catalog: FolderCatalog) -> dict[str, list[str]]:
    """yaml 键 -> 相对路径（系统分隔符）。只挂现用目录。"""
    root = Path(lib.path)
    acc: dict[str, list[str]] = {}
    if not root.is_dir():
        return acc
    official = {item.lower() for item in catalog.all_dir_names()}
    if lib.structure == "standard":
        for name in catalog.canonical_names():
            if (root / name).is_dir():
                _add(acc, name, name)
        return acc
    for child in _subdirs(root):
        low = child.name.lower()
        if low == "shared":
            for sub in _subdirs(child):
                canon = catalog.canonical_of(sub.name)
                if canon and sub.name.lower() == canon.lower():
                    _add(acc, canon, os.path.join("shared", canon))
                elif sub.name.lower() not in official:
                    _add(acc, sub.name, os.path.join("shared", sub.name))
            continue
        if low in official:
            continue
        for name in catalog.canonical_names():
            if (child / name).is_dir():
                _add(acc, name, os.path.join(child.name, name))
    return acc


def _add(acc: dict[str, list[str]], key: str, relative: str) -> None:
    bucket = acc.setdefault(key, [])
    if relative not in bucket:
        bucket.append(relative)


def _render_block(state: LocalState, catalog: FolderCatalog) -> str:
    lines: list[str] = []
    for lib in state.libraries:
        section = lib.yaml_id or "comfyuihelp"
        lines.append(f"{section}:")
        lines.append(f"  base_path: {_yaml_quote(str(Path(lib.path)))}")
        mounted = _mounted(lib, catalog)
        for key, paths in mounted.items():
            lines.append(f"  {key}: {_yaml_paths(paths)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _yaml_paths(paths: list[str]) -> str:
    if len(paths) == 1:
        return _yaml_quote(paths[0])
    body = "\n".join(f"    {item}" for item in paths)
    return "|-\n" + body


def _yaml_quote(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _splice(original: str, block: str) -> str:
    payload = f"{_YAML_BEGIN}\n{block.rstrip()}\n{_YAML_END}\n"
    if _YAML_BEGIN in original and _YAML_END in original:
        pre, rest = original.split(_YAML_BEGIN, 1)
        _, post = rest.split(_YAML_END, 1)
        prefix = pre.rstrip()
        suffix = post.lstrip("\r\n")
        pieces = [piece for piece in (prefix, payload.rstrip(), suffix) if piece]
        return "\n\n".join(pieces) + "\n"
    if not original.strip():
        return payload
    return original.rstrip() + "\n\n" + payload
