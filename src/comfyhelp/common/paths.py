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
    # 配置在 src 的上一级。
    here = Path(__file__).resolve()
    for folder in here.parents:
        if folder.name == "src":
            return folder.parent
    return here.parents[3]


def settings_path() -> Path:
    """设置文件：由用户首次配置后生成，不随仓库分发。"""
    return tool_root() / "settings.json"


def legacy_settings_path() -> Path:
    """旧版路径（bin/settings.json），仅用于迁移。"""
    return tool_root() / "bin" / "settings.json"


def name_map_path() -> Path:
    return tool_root() / "name_map.json"


def extensions_path() -> Path:
    """已安装扩展的本地记录，含上次查到的远端提交。"""
    return tool_root() / "extensions.json"


def packages_path() -> Path:
    """已安装 pip 包的本地记录，含上次查到的 PyPI 版本。"""
    return tool_root() / "packages.json"


def resolve_install(configured: str | Path) -> tuple[Path, Path]:
    """由设置里的 models 目录得到 (ComfyUI 根目录, models 目录)。

    根目录放 folder_paths.py、extra_model_paths.yaml、custom_nodes、user。
    若传入的已经是带 folder_paths.py 的根目录，仍能拆出其中的 models。
    """
    base = Path(configured)
    if not str(configured).strip():
        return Path(), Path()
    if base.name.lower() == "models":
        return base.parent, base
    if (base / "folder_paths.py").is_file() or (base / "models").is_dir():
        return base, base / "models"
    return base.parent, base


def comfyui_root(configured: str | Path) -> Path:
    root, _models = resolve_install(configured)
    return root


def models_dir(configured: str | Path) -> Path:
    _root, models = resolve_install(configured)
    return models


def workflows_dir(configured: str | Path) -> Path:
    return comfyui_root(configured) / "user" / "default" / "workflows"
