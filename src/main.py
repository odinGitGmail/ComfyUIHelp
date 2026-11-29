"""ComfyUIHelp 启动入口。"""

from __future__ import annotations

import sys
from pathlib import Path

# 保证以脚本方式运行时能找到 comfyhelp 包
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QWidget

from comfyhelp.common.crash_log import install as install_crash_log
from comfyhelp.main_window import MainWindow


class App(QApplication):
    """所有窗口都不响应 Esc 关闭。下拉菜单仍可用 Esc 收起。"""

    def notify(self, receiver, event):
        if (
            event.type() == QEvent.Type.KeyPress
            and isinstance(event, QKeyEvent)
            and event.key() == Qt.Key.Key_Escape
            and isinstance(receiver, QWidget)
        ):
            window = receiver.window()
            if window is not None and not (window.windowFlags() & Qt.WindowType.Popup):
                return True
        return super().notify(receiver, event)


def main() -> int:
    install_crash_log()
    app = App(sys.argv)
    app.setApplicationName("ComfyUIHelp")
    window = MainWindow()
    # 无 settings.json 时必须先设置，取消则退出
    if not window.ensure_settings_ready():
        return 0
    window.show()
    window.start_comfyui_update_check(False)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
