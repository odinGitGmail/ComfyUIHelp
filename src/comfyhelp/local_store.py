"""外部库、目录记录与下载目标。只写 local.json，不写 settings.json。"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .paths import tool_root


def local_json_path() -> Path:
    return tool_root() / "local.json"


def norm_dir(path: str) -> str:
    text = str(path or "").strip().strip('"')
    if not text:
        return ""
    return os.path.normcase(os.path.normpath(text))


@dataclass
class LibraryRecord:
    path: str
    structure: str  # standard | comfyHelp
    initialized: int = 0
    yaml_id: str = ""

    def structure_label(self) -> str:
        return "官方" if self.structure == "standard" else "comfyHelp"


@dataclass
class LocalState:
    libraries: list[LibraryRecord] = field(default_factory=list)
    bindings: list[dict[str, str]] = field(default_factory=list)
    download_path: str = ""
    download_architecture: str = ""
    comfyui_version: str = ""
    comfyui_dir: str = ""
    model_folders: dict[str, list[str]] = field(default_factory=dict)
    folder_alias: dict[str, str] = field(default_factory=dict)

    def active_by_path(self, path: str) -> LibraryRecord | None:
        key = norm_dir(path)
        for item in self.libraries:
            if norm_dir(item.path) == key:
                return item
        return None

    def binding_structure(self, path: str) -> str:
        key = norm_dir(path)
        for item in self.bindings:
            if norm_dir(item.get("path", "")) == key:
                return str(item.get("structure", "") or "")
        return ""

    def remember_binding(self, path: str, structure: str) -> None:
        key = norm_dir(path)
        for item in self.bindings:
            if norm_dir(item.get("path", "")) == key:
                item["path"] = path
                item["structure"] = structure
                return
        self.bindings.append({"path": path, "structure": structure})

    def next_yaml_id(self) -> str:
        used = {item.yaml_id for item in self.libraries if item.yaml_id}
        number = 1
        while f"comfyuihelp_{number}" in used:
            number += 1
        return f"comfyuihelp_{number}"


def load_local() -> LocalState:
    path = local_json_path()
    if not path.is_file():
        return LocalState()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return LocalState()
    if not isinstance(data, dict):
        return LocalState()
    libraries: list[LibraryRecord] = []
    for item in data.get("external_libraries") or []:
        if not isinstance(item, dict):
            continue
        lib_path = str(item.get("path", "") or "").strip()
        structure = str(item.get("structure", "") or "").strip()
        if not lib_path or structure not in ("standard", "comfyHelp"):
            continue
        libraries.append(
            LibraryRecord(
                path=lib_path,
                structure=structure,
                initialized=1 if int(item.get("initialized", 0) or 0) else 0,
                yaml_id=str(item.get("yaml_id", "") or "").strip(),
            )
        )
    bindings = []
    for item in data.get("structure_bindings") or []:
        if not isinstance(item, dict):
            continue
        lib_path = str(item.get("path", "") or "").strip()
        structure = str(item.get("structure", "") or "").strip()
        if lib_path and structure in ("standard", "comfyHelp"):
            bindings.append({"path": lib_path, "structure": structure})
    target = data.get("download_target") or {}
    if not isinstance(target, dict):
        target = {}
    folders = data.get("model_folders") or {}
    if not isinstance(folders, dict):
        folders = {}
    alias = data.get("folder_alias") or {}
    if not isinstance(alias, dict):
        alias = {}
    return LocalState(
        libraries=libraries,
        bindings=bindings,
        download_path=str(target.get("path", "") or "").strip(),
        download_architecture=str(target.get("architecture", "") or "").strip(),
        comfyui_version=str(data.get("comfyui_version", "") or ""),
        comfyui_dir=str(data.get("comfyui_dir", "") or ""),
        model_folders={str(k): [str(x) for x in v] for k, v in folders.items() if isinstance(v, list)},
        folder_alias={str(k): str(v) for k, v in alias.items()},
    )


def save_local(state: LocalState) -> None:
    path = local_json_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "external_libraries": [
            {
                "path": item.path,
                "structure": item.structure,
                "initialized": item.initialized,
                "yaml_id": item.yaml_id,
            }
            for item in state.libraries
        ],
        "structure_bindings": state.bindings,
        "download_target": {
            "path": state.download_path,
            "architecture": state.download_architecture,
        },
        "comfyui_version": state.comfyui_version,
        "comfyui_dir": state.comfyui_dir,
        "model_folders": state.model_folders,
        "folder_alias": state.folder_alias,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
