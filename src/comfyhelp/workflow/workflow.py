"""工作流 JSON 中的改名还原。"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from ..models.mapping import MapEntry, reverse_lookup


def load_workflow(path: str | Path) -> Any:
    text = Path(path).read_text(encoding="utf-8")
    return json.loads(text)


def save_workflow(data: Any, path: str | Path) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def restore_original_names(workflow: Any, entries: list[MapEntry]) -> tuple[Any, int]:
    """
    将工作流中的改名（可含路径）还原为原名。
    返回 (新数据, 替换次数)。
    """
    renamed_to_original = reverse_lookup(entries)
    if not renamed_to_original:
        return deepcopy(workflow), 0

    # 长路径优先，避免短名误伤（虽然是精确匹配，排序仍更稳妥）
    keys = sorted(renamed_to_original.keys(), key=len, reverse=True)
    counter = {"n": 0}

    def replace_str(value: str) -> str:
        # 精确匹配完整改名路径（含 xxx/xxx/xxx.safetensors）
        if value in renamed_to_original:
            counter["n"] += 1
            return renamed_to_original[value]
        # 兼容偶发正斜杠/反斜杠差异
        normalized = value.replace("\\", "/")
        if normalized in renamed_to_original:
            counter["n"] += 1
            return renamed_to_original[normalized]
        for key in keys:
            if normalized == key.replace("\\", "/"):
                counter["n"] += 1
                return renamed_to_original[key]
        return value

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, str):
            return replace_str(node)
        return node

    restored = walk(deepcopy(workflow))
    return restored, counter["n"]


def make_share_filename(source_path: str | Path) -> str:
    src = Path(source_path)
    return f"{src.stem}_original{src.suffix or '.json'}"
