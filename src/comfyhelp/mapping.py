"""文件名映射 JSON 读写。"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .paths import name_map_path


@dataclass
class MapEntry:
    type: str
    original: str
    renamed: str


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
        if typ and original and renamed:
            result.append(MapEntry(type=typ, original=original, renamed=renamed))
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


def reverse_lookup(entries: list[MapEntry]) -> dict[str, str]:
    """改名路径 -> 原名。同改名多条时后者覆盖（少见）。"""
    return {e.renamed: e.original for e in entries}
