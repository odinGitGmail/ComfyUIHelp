"""核对目录解析与 comfyHelp 路径规则。"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyhelp.models.folder_catalog import read_folder_catalog
from comfyhelp.models.install_paths import parse_comfyhelp_rename, parse_leading_type
from comfyhelp.models.library_layout import _render_block, _splice
from comfyhelp.models.local_store import LibraryRecord, LocalState

COMFY = Path(r"D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI")


def main() -> None:
    catalog = read_folder_catalog(COMFY)
    assert catalog is not None
    assert catalog.canonical_of("unet") == "diffusion_models"
    assert catalog.canonical_of("clip") == "text_encoders"
    assert catalog.canonical_of("t2i_adapter") == "controlnet"
    assert "unet" not in catalog.canonical_names()
    assert "diffusion_models" in catalog.canonical_names()

    with tempfile.TemporaryDirectory() as tmp:
        models = Path(tmp) / "models"
        (models / "pony").mkdir(parents=True)
        (models / "facerestore_models").mkdir()
        ok = parse_comfyhelp_rename("SDXL/unet/xxx.safetensors", catalog, tmp)
        assert ok.ok, ok.error
        assert ok.model_type == "diffusion_models"
        assert ok.full_relative == "SDXL/diffusion_models/xxx.safetensors"
        assert ok.mapped_name == "xxx.safetensors"
        assert ok.notes

        bad = parse_comfyhelp_rename("SDXL/pony/checkpoints/xxx.safetensors", catalog, tmp)
        assert not bad.ok

        good = parse_comfyhelp_rename("SDXL/checkpoints/pony/xxx.safetensors", catalog, tmp)
        assert not good.ok  # 内部有 pony 目录，应标红
        assert "pony" in good.error

        plain = parse_comfyhelp_rename("Flux/checkpoints/base/xxx.safetensors", catalog, tmp)
        assert plain.ok, plain.error
        assert plain.mapped_name == "base/xxx.safetensors"

        shared_old = parse_comfyhelp_rename("shared/clip/a.safetensors", catalog, tmp)
        assert shared_old.ok, shared_old.error
        assert shared_old.full_relative == "shared/text_encoders/a.safetensors"

        missing = parse_comfyhelp_rename("shared/facerestore_models/a.pth", catalog, Path(tmp) / "nope")
        assert not missing.ok
        face_root = Path(tmp)
        found = parse_comfyhelp_rename("shared/facerestore_models/a.pth", catalog, face_root)
        assert found.ok, found.error

        standard = parse_leading_type("unet/pony/xxx.safetensors", catalog)
        assert standard.model_type == "diffusion_models"
        assert standard.full_relative == "diffusion_models/pony/xxx.safetensors"
        assert standard.mapped_name == "pony/xxx.safetensors"

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        (root / "SDXL" / "checkpoints").mkdir(parents=True)
        state = LocalState(
            libraries=[LibraryRecord(path=str(root), structure="comfyHelp", yaml_id="comfyuihelp_1")],
            download_path=str(root),
            download_architecture="SDXL",
        )
        block = _render_block(state, catalog)
        assert "comfyuihelp_1:" in block
        assert "checkpoints:" in block
        assert "is_default" not in block
        text = _splice("other:\n  base_path: keep\n", block)
        assert text.startswith("other:")
        assert "comfyuihelp begin" in text
        assert "keep" in text
    print("ok")


if __name__ == "__main__":
    main()
