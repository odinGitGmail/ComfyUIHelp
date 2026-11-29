"""文件名映射 JSON 读写。"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from ..common.paths import models_dir, name_map_path


@dataclass
class MapEntry:
    type: str
    original: str
    renamed: str
    location: str = "internal"  # internal | external
    disk_path: str = ""  # 相对所选根目录的路径，用于定位磁盘文件
    library_path: str = ""  # 外部库根目录；内部为空


def load_mapping() -> list[MapEntry]:
    path = name_map_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    result: list[MapEntry] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        typ = str(item.get("type", "") or "").strip()
        original = str(item.get("original", "") or "").strip()
        renamed = str(item.get("renamed", "") or "").strip()
        location = str(item.get("location", "") or "internal").strip().lower()
        if location not in ("internal", "external"):
            location = "internal"
        disk_path = str(item.get("disk_path", "") or "").strip().replace("\\", "/")
        library_path = str(item.get("library_path", "") or "").strip()
        if typ and original and renamed:
            result.append(
                MapEntry(
                    type=typ,
                    original=original,
                    renamed=renamed,
                    location=location,
                    disk_path=disk_path or renamed,
                    library_path=library_path,
                )
            )
    return result


def save_mapping(entries: list[MapEntry]) -> None:
    path = name_map_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(e) for e in entries]
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def upsert_entries(existing: list[MapEntry], incoming: list[MapEntry]) -> list[MapEntry]:
    """按 (type, original) 更新或追加。"""
    index = {(e.type, e.original): i for i, e in enumerate(existing)}
    merged = list(existing)
    for item in incoming:
        key = (item.type, item.original)
        if key in index:
            merged[index[key]] = item
        else:
            index[key] = len(merged)
            merged.append(item)
    return merged


def model_file_path(
    entry: MapEntry,
    comfyui_dir: str | Path,
    external_models_dir: str | Path = "",
    library_paths: list[str] | None = None,
) -> Path | None:
    """根据安装位置拼出模型文件路径。路径非法时返回 None。"""
    relative = (entry.disk_path or entry.renamed).replace("\\", "/").strip("/")
    parts = [part for part in relative.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    relative_path = Path(*parts)
    if entry.location == "external":
        root = entry.library_path.strip()
        if not root:
            choices = [item for item in (library_paths or []) if str(item).strip()]
            if len(choices) == 1:
                root = choices[0]
            elif str(external_models_dir).strip():
                root = str(external_models_dir)
        if not root:
            return None
        return Path(root) / relative_path
    if not str(comfyui_dir).strip() or not entry.type:
        return None
    return models_dir(comfyui_dir) / entry.type / relative_path


def reverse_lookup(entries: list[MapEntry]) -> dict[str, str]:
    """改名路径 -> 原名。同改名多条时后者覆盖（少见）。"""
    return {e.renamed: e.original for e in entries}
