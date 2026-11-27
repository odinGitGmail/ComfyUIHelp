"""ComfyUIHelp 启动入口。"""

from __future__ import annotations

import sys
from pathlib import Path

# 保证以脚本方式运行时能找到 comfyhelp 包
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from PySide6.QtWidgets import QApplication

from comfyhelp.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("ComfyUIHelp")
    window = MainWindow()
    # 无 settings.json 时必须先设置，取消则退出
    if not window.ensure_settings_ready():
        return 0
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
