"""工具根目录与常用路径。"""

from __future__ import annotations

import sys
from pathlib import Path


def tool_root() -> Path:
    """
    返回工具根目录（settings.json / name_map.json 所在处）。
    - 开发：仓库根（src 的上一级）
    - PyInstaller 打包：可执行文件所在目录
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # src/comfyhelp/paths.py -> parents[2] == 工具根
    return Path(__file__).resolve().parents[2]


def settings_path() -> Path:
    """设置文件：由用户首次配置后生成，不随仓库分发。"""
    return tool_root() / "settings.json"


def legacy_settings_path() -> Path:
    """旧版路径（bin/settings.json），仅用于迁移。"""
    return tool_root() / "bin" / "settings.json"


def name_map_path() -> Path:
    return tool_root() / "name_map.json"


def models_dir(comfyui_dir: str | Path) -> Path:
    return Path(comfyui_dir) / "models"


def workflows_dir(comfyui_dir: str | Path) -> Path:
    return Path(comfyui_dir) / "user" / "default" / "workflows"
