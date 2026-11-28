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

# folder_paths.py 读不到时的兜底。前八个是 ComfyUI 的 supported_pt_extensions，后两个是常见自定义权重。
MODEL_EXTS = {
    ".ckpt",
    ".pt",
    ".pt2",
    ".bin",
    ".pth",
    ".safetensors",
    ".pkl",
    ".sft",
    ".gguf",
    ".onnx",
}


@dataclass(frozen=True)
class ModelRef:
    model_type: str
    name: str  # 工作流中的原始字符串（可含相对路径）


def _norm_name(name: str) -> str:
    return name.strip().replace("\\", "/")


# 输出 type / 节点 type 里的词 -> 模型目录。靠前的更具体，避免 clip 吃掉 clip_vision。
_TYPE_RULES: tuple[tuple[str, str], ...] = (
    ("clipvision", "clip_vision"),
    ("textencoder", "text_encoders"),
    ("controlnet", "controlnet"),
    ("t2iadapter", "controlnet"),
    ("upscalemodel", "upscale_models"),
    ("latentupscale", "latent_upscale_models"),
    ("stylemodel", "style_models"),
    ("hypernetwork", "hypernetworks"),
    ("gligen", "gligen"),
    ("photomaker", "photomaker"),
    ("checkpoint", "checkpoints"),
    ("lora", "loras"),
    ("vae", "vae"),
    ("unet", "diffusion_models"),
    ("diffusion", "diffusion_models"),
    ("videomodel", "diffusion_models"),
    ("modelloader", "diffusion_models"),
    ("clip", "text_encoders"),
)

_NOT_MODEL_LOADERS = {"loadimage", "loadimagemask", "loadimages", "loadlatent", "loadaudio", "load3d"}


def _compact(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def _is_filename(name: str) -> bool:
    """加载器控件里的文件名。不限制扩展名，但排除 fp16 这种没有点的选项。"""
    text = name.strip()
    if not text or text in {".", ".."}:
        return False
    base = text.replace("\\", "/").rsplit("/", 1)[-1]
    return "." in base and not base.startswith(".")


def _folder_from_words(text: str) -> str | None:
    compact = _compact(text)
    for needle, folder in _TYPE_RULES:
        if needle in compact:
            return folder
    return None


def _folder_for_node(node: dict) -> str | None:
    """先认内置节点名，再用输出 type，最后用节点 type。"""
    ntype = str(node.get("type") or node.get("class_type") or "")
    known = NODE_WIDGET_MODEL.get(ntype)
    if known:
        return known[0]
    outputs = node.get("outputs")
    if isinstance(outputs, list):
        for output in outputs:
            if not isinstance(output, dict):
                continue
            folder = _folder_from_words(str(output.get("type") or ""))
            if folder:
                return folder
    compact = _compact(ntype)
    if compact in _NOT_MODEL_LOADERS or compact.startswith("loadimage"):
        return None
    if "loader" not in compact and not compact.startswith("load"):
        return None
    return _folder_from_words(ntype)


def _filenames_in(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if _is_filename(value) else []
    if isinstance(value, list):
        found: list[str] = []
        for item in value:
            if isinstance(item, str) and _is_filename(item):
                found.append(item)
        return found
    if isinstance(value, dict):
        found = []
        for item in value.values():
            if isinstance(item, str) and _is_filename(item):
                found.append(item)
        return found
    return []


def extract_model_refs(workflow: Any, extensions: set[str] | None = None) -> list[ModelRef]:
    """按节点 type 提取模型引用。extensions 保留给旧调用，识别不再靠扩展名白名单。"""
    del extensions
    found: dict[str, ModelRef] = {}

    def add(model_type: str, name: str) -> None:
        name = _norm_name(name)
        if not name or not model_type or not _is_filename(name):
            return
        key = (model_type.lower(), name.lower())
        if key in found:
            return
        found[key] = ModelRef(model_type=model_type, name=name)

    def consume(node: dict) -> None:
        folder = _folder_for_node(node)
        if folder:
            for name in _filenames_in(node.get("widgets_values")):
                add(folder, name)
            inputs = node.get("inputs")
            if isinstance(inputs, dict):
                for name in _filenames_in(list(inputs.values())):
                    add(folder, name)
            return
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            return
        for key, val in inputs.items():
            if key in FIELD_TO_TYPE and isinstance(val, str):
                add(FIELD_TO_TYPE[key], val)

    if isinstance(workflow, dict) and workflow and all(
        isinstance(v, dict) and "class_type" in v for v in workflow.values()
    ):
        for node in workflow.values():
            consume(node)

    nodes = workflow.get("nodes") if isinstance(workflow, dict) else None
    if isinstance(nodes, list):
        for node in nodes:
            if isinstance(node, dict):
                consume(node)

    if isinstance(workflow, dict) and isinstance(workflow.get("prompt"), (dict, list)):
        for item in extract_model_refs(workflow["prompt"]):
            add(item.model_type, item.name)

    return list(found.values())
