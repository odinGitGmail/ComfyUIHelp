"""把输出目录写进 Comfy Desktop 的 settings.json。只改 outputDir。"""

from __future__ import annotations

import json
import os
from pathlib import Path


def desktop_settings_path() -> Path:
    appdata = os.environ.get("APPDATA", "")
    return Path(appdata) / "Comfy Desktop" / "settings.json"


def write_desktop_output_dir(output_dir: str) -> str:
    """路径为空时不改桌面版。成功返回空字符串，失败返回原因。"""
    text = output_dir.strip()
    if not text:
        return ""
    target = desktop_settings_path()
    if not target.is_file():
        return f"未找到 Comfy Desktop 设置：{target}"
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"无法读取 Comfy Desktop 设置：{exc}"
    if not isinstance(data, dict):
        return "Comfy Desktop 设置不是对象，未改 outputDir"
    data["outputDir"] = text
    try:
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        return f"无法写入 Comfy Desktop 设置：{exc}"
    return ""
