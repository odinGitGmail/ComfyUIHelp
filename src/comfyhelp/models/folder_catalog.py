"""从用户的 ComfyUI folder_paths.py 读取模型目录，不写死新旧名字。"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..common.paths import comfyui_root

_EXCLUDED_KEYS = {"configs", "custom_nodes", "datasets"}
_VERSION_RE = re.compile(r"""__version__\s*=\s*["']([^"']+)["']""")


@dataclass
class FolderCatalog:
    """键 -> 该键下的真实目录名。alias 为旧目录名 -> 现用目录名。"""

    folders: dict[str, list[str]] = field(default_factory=dict)
    alias: dict[str, str] = field(default_factory=dict)

    def canonical_names(self) -> list[str]:
        """每个键只保留现用目录：键名本身在列表里就用键名，否则用列表第一项。"""
        names: list[str] = []
        seen: set[str] = set()
        for key, dirs in self.folders.items():
            if key in dirs:
                name = key
            elif dirs:
                name = dirs[0]
            else:
                continue
            if name.lower() in seen:
                continue
            seen.add(name.lower())
            names.append(name)
        return names

    def all_dir_names(self) -> set[str]:
        names: set[str] = set()
        for key, dirs in self.folders.items():
            names.add(key)
            names.update(dirs)
        return names

    def canonical_of(self, folder_name: str) -> str | None:
        """目录名若是官方类型或旧别名，返回现用目录名。"""
        low = folder_name.lower()
        for src, dst in self.alias.items():
            if src.lower() == low:
                return dst
        for key, dirs in self.folders.items():
            if key.lower() == low:
                return key if key in dirs else (dirs[0] if dirs else key)
            for dirname in dirs:
                if dirname.lower() == low:
                    if key in dirs:
                        return key
                    return dirname
        return None

    def key_for(self, folder_name: str) -> str | None:
        """工作流或目录名对应的 folder_paths 键。"""
        low = folder_name.lower()
        canon = self.canonical_of(folder_name)
        if canon is not None:
            for key, dirs in self.folders.items():
                if key.lower() == canon.lower() or any(d.lower() == canon.lower() for d in dirs):
                    if key in dirs and key.lower() == canon.lower():
                        return key
                    if any(d.lower() == canon.lower() for d in dirs):
                        return key
        for key, dirs in self.folders.items():
            if key.lower() == low or any(d.lower() == low for d in dirs):
                return key
        return None

    def internal_dir_names(self, key: str) -> list[str]:
        for name, dirs in self.folders.items():
            if name.lower() == key.lower():
                return list(dirs)
        return []


def read_comfyui_version(comfyui_dir: str | Path) -> str:
    path = comfyui_root(comfyui_dir) / "comfyui_version.py"
    if not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    match = _VERSION_RE.search(text)
    return match.group(1).strip() if match else ""


def read_folder_catalog(comfyui_dir: str | Path) -> FolderCatalog | None:
    path = comfyui_root(comfyui_dir) / "folder_paths.py"
    if not path.is_file():
        return None
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return None
    folders = _extract_folders(tree)
    legacy = _extract_legacy(tree)
    alias: dict[str, str] = {}
    for key, dirs in folders.items():
        if key in dirs:
            for dirname in dirs:
                if dirname.lower() != key.lower():
                    alias[dirname] = key
    for src, dst_key in legacy.items():
        dirs = folders.get(dst_key)
        if not dirs:
            continue
        canon = dst_key if dst_key in dirs else dirs[0]
        alias[src] = canon
    return FolderCatalog(folders=folders, alias=alias)


def _extract_folders(tree: ast.AST) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Subscript):
            continue
        if not isinstance(target.value, ast.Name) or target.value.id != "folder_names_and_paths":
            continue
        key = _const_str(target.slice)
        if not key or key in _EXCLUDED_KEYS:
            continue
        dirs = _join_dir_names(node.value)
        if dirs:
            found[key] = dirs
    return found


def _extract_legacy(tree: ast.AST) -> dict[str, str]:
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or node.name != "map_legacy":
            continue
        for child in ast.walk(node):
            if not isinstance(child, ast.Assign):
                continue
            if not isinstance(child.value, ast.Dict):
                continue
            result: dict[str, str] = {}
            for raw_key, raw_val in zip(child.value.keys, child.value.values):
                key = _const_str(raw_key)
                val = _const_str(raw_val)
                if key and val:
                    result[key] = val
            if result:
                return result
    return {}


def _join_dir_names(value: ast.AST) -> list[str]:
    """取出赋值右边列表里、基于 models_dir 的目录名。"""
    seq = value
    if isinstance(value, ast.Tuple) and value.elts:
        seq = value.elts[0]
    if not isinstance(seq, (ast.List, ast.Tuple)):
        return []
    names: list[str] = []
    for elt in seq.elts:
        name = _models_dir_join(elt)
        if name and name not in names:
            names.append(name)
    return names


def _models_dir_join(node: ast.AST) -> str | None:
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if not isinstance(func, ast.Attribute) or func.attr != "join":
        return None
    if len(node.args) < 2:
        return None
    base = node.args[0]
    if not isinstance(base, ast.Name) or base.id != "models_dir":
        return None
    return _const_str(node.args[1])


def _const_str(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None
