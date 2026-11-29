"""本地模型扫描与模糊匹配。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..models.folder_catalog import FolderCatalog
from .model_refs import MODEL_EXTS, ModelRef
from ..common.paths import models_dir

_SPLIT_RE = re.compile(r"[-._]+")


@dataclass
class LocalCandidate:
    label: str
    relative: str


@dataclass
class MissingModelItem:
    ref: ModelRef
    candidates: list[LocalCandidate] = field(default_factory=list)
    selected: str | None = None  # 写回工作流的相对路径


def tokenize_model_name(name: str) -> list[str]:
    """按 - . _ 分词，去掉扩展名，忽略空段。"""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    lower = base.lower()
    for ext in sorted(MODEL_EXTS, key=len, reverse=True):
        if lower.endswith(ext):
            base = base[: -len(ext)]
            break
    parts = [p for p in _SPLIT_RE.split(base) if p]
    return [p.lower() for p in parts]


def fuzzy_match(workflow_name: str, local_name: str) -> bool:
    """工作流某一段被本地文件名（整名小写）包含即匹配。"""
    tokens = tokenize_model_name(workflow_name)
    if not tokens:
        return False
    local = local_name.replace("\\", "/").lower()
    # 本地也去掉路径只比文件名，同时允许相对路径整串包含
    local_base = local.rsplit("/", 1)[-1]
    haystacks = (local, local_base)
    for token in tokens:
        if len(token) < 2:
            # 过短段易误伤，跳过单字符
            continue
        if any(token in h for h in haystacks):
            return True
    return False


def list_files_under(root: Path) -> list[str]:
    """列出目录下模型文件的相对路径（/ 分隔）。"""
    if not root.is_dir():
        return []
    result: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in MODEL_EXTS:
            continue
        result.append(path.relative_to(root).as_posix())
    return result


def list_local_models(comfyui_dir: str | Path, model_type: str) -> list[str]:
    """列出内部类型目录下所有模型相对路径（/ 分隔）。"""
    return sorted(list_files_under(models_dir(comfyui_dir) / model_type), key=str.lower)


def _file_exists(root: Path, name: str) -> bool:
    rel = name.replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/"):
        return False
    return (root / Path(rel)).is_file()


def search_roots(comfyui_dir: str | Path, model_type: str, catalog, libraries) -> list[tuple[Path, str]]:
    """内部该类型的全部登记目录，加上外部库里 yaml 会挂上的现用目录。"""
    roots: list[tuple[Path, str]] = []
    key = catalog.key_for(model_type) if catalog is not None else None
    internal_names = catalog.internal_dir_names(key) if key else [model_type]
    if not internal_names:
        internal_names = [model_type]
    models = models_dir(comfyui_dir)
    for name in internal_names:
        roots.append((models / name, "内部"))
    canon = catalog.canonical_of(model_type) if catalog is not None else None
    canon = canon or model_type
    official = {item.lower() for item in catalog.all_dir_names()} if catalog is not None else set()
    for lib in libraries or []:
        root = Path(lib.path)
        if lib.structure == "standard":
            folder = root / canon
            if folder.is_dir():
                roots.append((folder, f"外部 {lib.path}"))
            continue
        if not root.is_dir():
            continue
        for child in sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name.lower()):
            low = child.name.lower()
            if low == "shared":
                custom = child / model_type
                typed = child / canon
                if typed.is_dir() and (canon.lower() in official or catalog.canonical_of(canon)):
                    roots.append((typed, f"外部 {lib.path}\\shared"))
                elif custom.is_dir() and model_type.lower() not in official:
                    roots.append((custom, f"外部 {lib.path}\\shared"))
                continue
            if low in official:
                continue
            folder = child / canon
            if folder.is_dir():
                roots.append((folder, f"外部 {lib.path}\\{child.name}"))
    return roots


def build_missing_items(
    comfyui_dir: str | Path,
    refs: list[ModelRef],
    catalog: FolderCatalog | None = None,
    libraries=None,
) -> list[MissingModelItem]:
    """内部和外部都查。精确相对路径任一处存在就不算缺少。"""
    catalog = catalog or FolderCatalog()
    items: list[MissingModelItem] = []
    file_cache: dict[str, list[str]] = {}
    for ref in refs:
        roots = search_roots(comfyui_dir, ref.model_type, catalog, libraries or [])
        if any(_file_exists(root, ref.name) for root, _label in roots):
            continue
        grouped: dict[str, list[str]] = {}
        for root, label in roots:
            cache_key = str(root)
            if cache_key not in file_cache:
                file_cache[cache_key] = list_files_under(root)
            for relative in file_cache[cache_key]:
                if fuzzy_match(ref.name, relative):
                    grouped.setdefault(relative, [])
                    if label not in grouped[relative]:
                        grouped[relative].append(label)
        candidates = [
            LocalCandidate(label=f"{'、'.join(sources)} · {relative}", relative=relative)
            for relative, sources in sorted(grouped.items(), key=lambda item: item[0].lower())
        ]
        items.append(MissingModelItem(ref=ref, candidates=candidates))
    return items
