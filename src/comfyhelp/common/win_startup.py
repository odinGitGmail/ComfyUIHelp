"""当前用户的开机启动。只登记本工具，不启动 Comfy Desktop。"""

from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "ComfyUIHelp"


def startup_supported() -> bool:
    return sys.platform == "win32"


def launch_command() -> str:
    """打包后启动 exe；源码运行时启动当前 Python 和 src/main.py。"""
    exe = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False):
        return f'"{exe}"'
    from .paths import tool_root

    main = tool_root() / "src" / "main.py"
    return f'"{exe}" "{main}"'


def startup_enabled() -> bool:
    if not startup_supported():
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, RUN_NAME)
    except OSError:
        return False
    return bool(str(value).strip())


def set_startup_enabled(enabled: bool) -> None:
    if not startup_supported():
        raise OSError("当前系统不能设置开机启动")
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, launch_command())
            return
        try:
            winreg.DeleteValue(key, RUN_NAME)
        except OSError:
            return
