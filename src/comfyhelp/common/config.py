"""设置读写。"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from .i18n import normalize_language
from .paths import comfyui_root, legacy_settings_path, models_dir, settings_path


@dataclass
class AppSettings:
    download_dir: str = ""
    comfyui_dir: str = ""
    share_dir: str = ""
    external_models_dir: str = ""
    comfyui_root: str = ""
    output_dir: str = ""
    language: str = "zh-CN"
    comfyui_launch_dir: str = ""

    def is_complete(self) -> bool:
        return bool(self.download_dir and self.comfyui_dir)


def migrate_legacy_settings_if_needed() -> None:
    """若根目录尚无 settings.json，但旧 bin 下有，则迁移一次。"""
    current = settings_path()
    legacy = legacy_settings_path()
    if current.exists() or not legacy.is_file():
        return
    try:
        shutil.copy2(legacy, current)
    except OSError:
        return


def settings_file_exists() -> bool:
    migrate_legacy_settings_if_needed()
    return settings_path().exists()


def load_settings() -> AppSettings:
    migrate_legacy_settings_if_needed()
    path = settings_path()
    if not path.exists():
        return AppSettings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return AppSettings()
    settings = AppSettings(
        download_dir=str(data.get("download_dir", "") or ""),
        comfyui_dir=str(data.get("comfyui_dir", "") or ""),
        share_dir=str(data.get("share_dir", "") or ""),
        external_models_dir=str(data.get("external_models_dir", "") or ""),
        comfyui_root=str(data.get("comfyui_root", "") or ""),
        output_dir=str(data.get("output_dir", "") or ""),
        language=normalize_language(str(data.get("language", "") or "")),
        comfyui_launch_dir=str(data.get("comfyui_launch_dir", "") or ""),
    )
    derived = _derived_root(settings.comfyui_dir)
    if settings.comfyui_dir.strip() and settings.comfyui_root != derived:
        settings.comfyui_root = derived
        save_settings(settings)
    else:
        settings.comfyui_root = derived
    return settings


def save_settings(settings: AppSettings) -> None:
    settings.comfyui_root = _derived_root(settings.comfyui_dir)
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(settings), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _derived_root(models_path: str) -> str:
    if not str(models_path).strip():
        return ""
    return str(comfyui_root(models_path))


def list_model_types(comfyui_dir: str | Path) -> list[str]:
    """列出 models 目录下的子目录名。"""
    root = models_dir(comfyui_dir)
    if not root.is_dir():
        return []
    names = [p.name for p in root.iterdir() if p.is_dir()]
    return sorted(names, key=str.lower)
