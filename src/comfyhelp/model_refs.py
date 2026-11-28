"""从工作流中提取模型引用（含类型）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# 输入字段名 -> models 子目录名
FIELD_TO_TYPE: dict[str, str] = {
    "ckpt_name": "checkpoints",
    "lora_name": "loras",
    "vae_name": "vae",
    "control_net_name": "controlnet",
    "controlnet_name": "controlnet",
    "clip_name": "clip",
    "clip_name1": "clip",
    "clip_name2": "clip",
    "clip_name3": "clip",
    "unet_name": "diffusion_models",
    "model_name": "checkpoints",
    "ipadapter_file": "ipadapter",
    "instantid_file": "instantid",
    "pulid_file": "pulid",
    "insightface": "insightface",
    "face_restore_model": "facerestore_models",
    "upscale_model_name": "upscale_models",
    "style_model_name": "style_models",
    "gligen_name": "gligen",
    "hypernetwork_name": "hypernetworks",
    "photomaker_model_name": "photomaker",
}

# UI 节点 type -> (models 子目录, widgets_values 下标)
NODE_WIDGET_MODEL: dict[str, tuple[str, int]] = {
    "CheckpointLoaderSimple": ("checkpoints", 0),
    "CheckpointLoader": ("checkpoints", 0),
    "unCLIPCheckpointLoader": ("checkpoints", 0),
    "LoraLoader": ("loras", 0),
    "LoraLoaderModelOnly": ("loras", 0),
    "VAELoader": ("vae", 0),
    "ControlNetLoader": ("controlnet", 0),
    "DiffControlNetLoader": ("controlnet", 0),
    "CLIPLoader": ("clip", 0),
    "DualCLIPLoader": ("clip", 0),
    "TripleCLIPLoader": ("clip", 0),
    "UNETLoader": ("diffusion_models", 0),
    "UpscaleModelLoader": ("upscale_models", 0),
    "HypernetworkLoader": ("hypernetworks", 0),
    "GLIGENLoader": ("gligen", 0),
    "StyleModelLoader": ("style_models", 0),
}

MODEL_EXTS = {".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".onnx", ".gguf", ".sft"}


@dataclass(frozen=True)
class ModelRef:
    model_type: str
    name: str  # 工作流中的原始字符串（可含相对路径）


def _norm_name(name: str) -> str:
    return name.strip().replace("\\", "/")


def _looks_like_model_file(name: str) -> bool:
    lower = name.lower().replace("\\", "/")
    if "/" in lower:
        lower = lower.rsplit("/", 1)[-1]
    for ext in MODEL_EXTS:
        if lower.endswith(ext):
            return True
    return False


def extract_model_refs(workflow: Any) -> list[ModelRef]:
    """提取去重后的模型引用。"""
    found: list[ModelRef] = []
    seen: set[tuple[str, str]] = set()

    def add(model_type: str, name: str) -> None:
        name = _norm_name(name)
        if not name or not _looks_like_model_file(name):
            return
        key = (model_type, name.lower())
        if key in seen:
            return
        seen.add(key)
        found.append(ModelRef(model_type=model_type, name=name))

    # API / prompt 格式
    if isinstance(workflow, dict) and workflow and all(
        isinstance(v, dict) and "class_type" in v for v in workflow.values()
    ):
        for node in workflow.values():
            inputs = node.get("inputs") or {}
            if not isinstance(inputs, dict):
                continue
            for key, val in inputs.items():
                if key in FIELD_TO_TYPE and isinstance(val, str):
                    add(FIELD_TO_TYPE[key], val)

    # 编辑器格式 nodes
    nodes = workflow.get("nodes") if isinstance(workflow, dict) else None
    if isinstance(nodes, list):
        for node in nodes:
            if not isinstance(node, dict):
                continue
            ntype = str(node.get("type") or "")
            widgets = node.get("widgets_values")
            if ntype in NODE_WIDGET_MODEL and isinstance(widgets, list):
                folder, idx = NODE_WIDGET_MODEL[ntype]
                if idx < len(widgets) and isinstance(widgets[idx], str):
                    add(folder, widgets[idx])
            # 额外扫 inputs（部分导出）
            inputs = node.get("inputs")
            if isinstance(inputs, dict):
                for key, val in inputs.items():
                    if key in FIELD_TO_TYPE and isinstance(val, str):
                        add(FIELD_TO_TYPE[key], val)

    # 嵌套 prompt
    if isinstance(workflow, dict) and "prompt" in workflow:
        found.extend(extract_model_refs(workflow["prompt"]))
        # 再去重
        uniq: list[ModelRef] = []
        seen2: set[tuple[str, str]] = set()
        for item in found:
            key = (item.model_type, item.name.lower())
            if key in seen2:
                continue
            seen2.add(key)
            uniq.append(item)
        return uniq

    return found
