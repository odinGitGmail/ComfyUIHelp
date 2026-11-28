"""设置读写。"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from .paths import legacy_settings_path, settings_path


@dataclass
class AppSettings:
    download_dir: str = ""
    comfyui_dir: str = ""
    share_dir: str = ""
    external_models_dir: str = ""

    def is_complete(self) -> bool:
        return bool(self.download_dir and self.comfyui_dir and self.share_dir)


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
    return AppSettings(
        download_dir=str(data.get("download_dir", "") or ""),
        comfyui_dir=str(data.get("comfyui_dir", "") or ""),
        share_dir=str(data.get("share_dir", "") or ""),
        external_models_dir=str(data.get("external_models_dir", "") or ""),
    )


def save_settings(settings: AppSettings) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(settings), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def list_model_types(comfyui_dir: str | Path) -> list[str]:
    """列出 ComfyUI/models 下所有子目录名。"""
    root = Path(comfyui_dir) / "models"
    if not root.is_dir():
        return []
    names = [p.name for p in root.iterdir() if p.is_dir()]
    return sorted(names, key=str.lower)
