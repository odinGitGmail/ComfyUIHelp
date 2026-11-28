"""打包 Windows 发布 zip 到 publish/win/。"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PUBLISH_WIN = ROOT / "publish" / "win"
DIST = ROOT / "build" / "pyinstaller_dist"
WORK = ROOT / "build" / "pyinstaller_work"


def read_version() -> str:
    init_file = SRC / "comfyhelp" / "__init__.py"
    text = init_file.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip("\"'")
    return "0.0.0"


def run_pyinstaller(version: str) -> Path:
    if DIST.exists():
        shutil.rmtree(DIST)
    if WORK.exists():
        shutil.rmtree(WORK)
    DIST.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)

    name = "ComfyUIHelp"
    icon = ROOT / "assets" / "comfyuihelp.ico"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        name,
        "--distpath",
        str(DIST),
        "--workpath",
        str(WORK),
        "--specpath",
        str(WORK),
    ]
    if icon.is_file():
        cmd.extend(["--icon", str(icon)])
    cmd.append(str(SRC / "main.py"))
    print("运行:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=str(ROOT))

    app_dir = DIST / name
    if not app_dir.is_dir():
        raise RuntimeError(f"未找到打包输出目录: {app_dir}")
    return app_dir


def make_zip(app_dir: Path, version: str) -> Path:
    PUBLISH_WIN.mkdir(parents=True, exist_ok=True)
    # 不区分 arm/amd：当前构建机架构一份即可（通常为 x64）
    zip_path = PUBLISH_WIN / f"ComfyUIHelp-{version}-win.zip"
    if zip_path.exists():
        zip_path.unlink()

    readme = app_dir / "使用说明.txt"
    readme.write_text(
        "\n".join(
            [
                "ComfyUIHelp Windows 发布包",
                f"版本: {version}",
                "",
                "1. 解压本 zip",
                "2. 双击 ComfyUIHelp.exe 启动",
                "3. 首次运行会弹出设置，生成 settings.json（与 exe 同目录）",
                "",
                "不要把 settings.json / name_map.json 提交到仓库。",
            ]
        ),
        encoding="utf-8",
    )

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file in app_dir.rglob("*"):
            if file.is_file():
                zf.write(file, file.relative_to(app_dir).as_posix())
    return zip_path


def main() -> int:
    version = read_version()
    print(f"版本: {version}")
    app_dir = run_pyinstaller(version)
    zip_path = make_zip(app_dir, version)
    print(f"已生成: {zip_path}")
    print(f"大小: {zip_path.stat().st_size / 1024 / 1024:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
