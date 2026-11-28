"""将生成的图标转为 128 及多尺寸 ICO。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC_CANDIDATES = [
    Path(r"C:\Users\Administrator\.cursor\projects\d-gitee-ComfyUIHelp\assets\comfyuihelp-icon.jpg"),
    ROOT / "assets" / "comfyuihelp-icon.jpg",
    ROOT / "assets" / "comfyuihelp-icon.png",
]
OUT_DIR = ROOT / "assets"


def main() -> None:
    src = next((p for p in SRC_CANDIDATES if p.is_file()), None)
    if src is None:
        raise SystemExit("未找到源图标文件")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.open(src).convert("RGBA")
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    square = img.crop((left, top, left + side, top + side))
    icon128 = square.resize((128, 128), Image.Resampling.LANCZOS)

    png_path = OUT_DIR / "comfyuihelp-128.png"
    ico_path = OUT_DIR / "comfyuihelp.ico"
    icon128.save(png_path)

    # Windows 常用多尺寸；含用户要求的 128
    sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128)]
    icon128.save(ico_path, format="ICO", sizes=sizes)

    print(f"PNG: {png_path}")
    print(f"ICO: {ico_path}")


if __name__ == "__main__":
    main()
