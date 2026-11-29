"""个性化主题：读写 theme.js，并把节点目录覆盖到 custom_nodes。"""

from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path

from ..extensions.extension_manager import custom_nodes_dir

PACKAGE_NAME = "ComfyUI-GlobalBorders"
THEME_COLORS: tuple[tuple[str, str], ...] = (
    ("defaultBorderColor", "默认边框颜色"),
    ("selectedBorderColor", "选中边框颜色"),
    ("selectedTitleColor", "选中时标题背景"),
    ("selectedTitleTextColor", "选中时标题文字"),
    ("nodeTextColor", "未选中时节点内文字"),
    ("groupTitleColor", "分组标题"),
)
THEME_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("边框", ("defaultBorderColor", "selectedBorderColor", "selectedTitleColor")),
    ("文本", ("selectedTitleTextColor", "nodeTextColor")),
    ("组", ("groupTitleColor",)),
)
# 与主题脚本里的初始值一致。脚本不在时用这份，设置页不再报错。
DEFAULT_THEME_COLORS: dict[str, str] = {
    "defaultBorderColor": "#3a506b",
    "selectedBorderColor": "#00e5ff",
    "selectedTitleColor": "#00a5b8",
    "selectedTitleTextColor": "#000000",
    "nodeTextColor": "#ececec",
    "groupTitleColor": "#ffffff",
}
_COLOR_KEYS = "|".join(re.escape(key) for key, _label in THEME_COLORS)
_COLOR_RE = re.compile(
    rf'^(\s*)(?P<key>{_COLOR_KEYS})\s*:\s*"(?P<hex>#[0-9a-fA-F]{{3,8}})"',
    re.MULTILINE,
)


def theme_package_dir() -> Path:
    return Path(__file__).resolve().parent / "customComfy" / PACKAGE_NAME


def theme_js_path() -> Path:
    return theme_package_dir() / "web" / "odinComfy" / "theme" / "theme.js"


def installed_package_dir(comfyui_dir: str) -> Path:
    return custom_nodes_dir(comfyui_dir) / PACKAGE_NAME


def read_theme_colors(path: Path | None = None) -> dict[str, str]:
    """读主题脚本里的颜色。文件不在或某一项缺失时，用默认颜色补上。"""
    colors = dict(DEFAULT_THEME_COLORS)
    target = path or theme_js_path()
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return colors
    found = {match.group("key"): match.group("hex") for match in _COLOR_RE.finditer(text)}
    colors.update(found)
    return colors


def theme_script_path(comfyui_dir: str = "") -> Path | None:
    """优先写程序自带的主题脚本。发布包里没有时，写已经装进 custom_nodes 的那份。"""
    bundled = theme_js_path()
    if bundled.is_file():
        return bundled
    if str(comfyui_dir).strip():
        installed = installed_package_dir(comfyui_dir) / "web" / "odinComfy" / "theme" / "theme.js"
        if installed.is_file():
            return installed
    return None


def write_theme_colors(colors: dict[str, str], path: Path | None = None) -> None:
    target = path or theme_js_path()
    text = target.read_text(encoding="utf-8")
    missing: list[str] = []

    def replace(match: re.Match[str]) -> str:
        key = match.group("key")
        if key not in colors:
            missing.append(key)
            return match.group(0)
        return f'{match.group(1)}{key}: "{colors[key]}"'

    updated = _COLOR_RE.sub(replace, text)
    if missing:
        raise ValueError(f"theme.js 缺少颜色：{', '.join(missing)}")
    target.write_text(updated, encoding="utf-8")


def install_theme_package(comfyui_dir: str) -> tuple[bool, str]:
    """整份覆盖到 custom_nodes。目录不存在时会创建目标。"""
    source = theme_package_dir()
    if not (source / "__init__.py").is_file():
        return False, f"找不到个性化主题目录：{source}"
    if not str(comfyui_dir).strip():
        return False, "请先设置 models 目录"
    dest_root = custom_nodes_dir(comfyui_dir)
    if not dest_root.parent.is_dir():
        return False, f"找不到 ComfyUI 根目录：{dest_root.parent}"
    dest_root.mkdir(parents=True, exist_ok=True)
    dest = dest_root / PACKAGE_NAME
    try:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(source, dest)
    except OSError as exc:
        return False, f"复制到 {dest} 失败：{exc}"
    return True, f"已覆盖 {dest}。重启 ComfyUI 后颜色才会变。"


def export_theme_zip(folder: str | Path) -> tuple[bool, str]:
    """把主题节点打成 zip，放进用户选的文件夹。"""
    source = theme_package_dir()
    if not (source / "__init__.py").is_file():
        return False, f"找不到个性化主题目录：{source}"
    target_dir = Path(folder)
    if not target_dir.is_dir():
        return False, f"导出文件夹不存在：{target_dir}"
    dest = target_dir / f"{PACKAGE_NAME}.zip"
    try:
        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in source.rglob("*"):
                if not path.is_file() or "__pycache__" in path.parts:
                    continue
                archive.write(path, Path(PACKAGE_NAME) / path.relative_to(source))
    except OSError as exc:
        return False, f"导出失败：{exc}"
    return True, f"已导出：{dest}"
