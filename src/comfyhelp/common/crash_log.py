"""把未捕获的报错和原生闪退写到工具根目录的 logs。"""

from __future__ import annotations

import faulthandler
import os
import sys
import threading
import traceback
from datetime import datetime

from .paths import tool_root

_fault_file = None


def install() -> None:
    folder = tool_root() / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    global _fault_file
    _fault_file = (folder / "fault.log").open("a", encoding="utf-8")
    _fault_file.write(f"\n---- {datetime.now():%Y-%m-%d %H:%M:%S} pid={os.getpid()} ----\n")
    _fault_file.flush()
    faulthandler.enable(_fault_file, all_threads=True)

    def _write(title: str, detail: str) -> None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = folder / f"crash-{stamp}.log"
        path.write_text(
            f"{datetime.now():%Y-%m-%d %H:%M:%S}\n{title}\nPython {sys.version}\n\n{detail}\n",
            encoding="utf-8",
        )

    def _excepthook(exc_type, exc, tb) -> None:
        _write("未捕获异常", "".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)

    def _thread_hook(args: threading.ExceptHookArgs) -> None:
        _write(
            f"线程 {args.thread.name if args.thread is not None else ''} 未捕获异常",
            "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)),
        )

    def _unraisable(args) -> None:
        err = args.exc_value
        _write("无法抛出的异常", f"{args.err_msg}\n{err!r}")

    sys.excepthook = _excepthook
    threading.excepthook = _thread_hook
    sys.unraisablehook = _unraisable
