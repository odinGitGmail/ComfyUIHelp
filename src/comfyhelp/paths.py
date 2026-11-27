"""工具根目录与常用路径。"""

from pathlib import Path


def tool_root() -> Path:
    """返回仓库/工具根目录（含 src、bin、publish）。"""
    # src/comfyhelp/paths.py -> parents[2] == 工具根
    return Path(__file__).resolve().parents[2]


def bin_dir() -> Path:
    """安装目录：设置等运行时文件放这里。"""
    path = tool_root() / "bin"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_path() -> Path:
    return bin_dir() / "settings.json"


def name_map_path() -> Path:
    return tool_root() / "name_map.json"


def models_dir(comfyui_dir: str | Path) -> Path:
    return Path(comfyui_dir) / "models"


def workflows_dir(comfyui_dir: str | Path) -> Path:
    return Path(comfyui_dir) / "user" / "default" / "workflows"
