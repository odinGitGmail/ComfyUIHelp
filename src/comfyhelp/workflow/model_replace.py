"""将工作流中的模型名替换为本地勾选路径。"""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def apply_model_replacements(
    workflow: Any,
    replacements: dict[str, str],
) -> tuple[Any, int]:
    """
    replacements: 工作流中的原字符串 -> 新相对路径（可含文件夹）。
    精确匹配字符串（兼容 \\ 与 /）。
    """
    if not replacements:
        return deepcopy(workflow), 0

    normalized = {k.replace("\\", "/"): v.replace("\\", "/") for k, v in replacements.items()}
    # 同时保留原始 key
    for k, v in list(replacements.items()):
        normalized[k] = v.replace("\\", "/")

    counter = {"n": 0}

    def replace_str(value: str) -> str:
        if value in normalized:
            counter["n"] += 1
            return normalized[value]
        norm = value.replace("\\", "/")
        if norm in normalized:
            counter["n"] += 1
            return normalized[norm]
        return value

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, str):
            return replace_str(node)
        return node

    return walk(deepcopy(workflow)), counter["n"]
