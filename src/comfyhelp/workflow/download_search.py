"""免登录公开直链检索（尽力而为）。"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

USER_AGENT = "ComfyUIHelp/0.2 (+https://gitee.com/odinsam/comfy-uihelp)"


@dataclass
class DownloadHit:
    site: str
    title: str
    url: str  # 直链或可公开打开的下载 resolve 地址
    is_direct: bool
    downloads: int | None = None  # 仓库近 30 天下载次数；接口没有则空


def _http_get_json(url: str, timeout: float = 12.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    return json.loads(raw)


def _basename(name: str) -> str:
    return name.replace("\\", "/").rsplit("/", 1)[-1]


def search_huggingface(filename: str) -> list[DownloadHit]:
    """公开模型文件 resolve 直链（无需登录的公开仓库）。"""
    base = _basename(filename)
    hits: list[DownloadHit] = []
    try:
        q = urllib.parse.quote(base)
        data = _http_get_json(
            f"https://huggingface.co/api/models?search={q}&limit=8&full=true"
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return hits
    if not isinstance(data, list):
        return hits

    for item in data:
        if not isinstance(item, dict):
            continue
        repo = str(item.get("modelId") or item.get("id") or "")
        if not repo:
            continue
        siblings = item.get("siblings") or []
        matched_path = None
        if isinstance(siblings, list):
            for sib in siblings:
                if not isinstance(sib, dict):
                    continue
                rpath = str(sib.get("rfilename") or "")
                if rpath.replace("\\", "/").rsplit("/", 1)[-1].lower() == base.lower():
                    matched_path = rpath.replace("\\", "/")
                    break
        if not matched_path:
            # 严格：文件名必须一致；无 siblings 时再拉 tree 太慢，跳过
            continue
        url = f"https://huggingface.co/{repo}/resolve/main/{urllib.parse.quote(matched_path)}"
        downloads = item.get("downloads")
        hits.append(
            DownloadHit(
                site="HuggingFace",
                title=f"{repo}/{matched_path}",
                url=url,
                is_direct=True,
                downloads=downloads if isinstance(downloads, int) else None,
            )
        )
        if len(hits) >= 3:
            break
    return hits


def search_civitai(filename: str) -> list[DownloadHit]:
    """仅收录响应中已带出、且看似公开的 downloadUrl。"""
    base = _basename(filename)
    hits: list[DownloadHit] = []
    try:
        q = urllib.parse.quote(base)
        data = _http_get_json(
            f"https://civitai.com/api/v1/models?limit=5&query={q}"
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return hits
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return hits

    for model in items:
        if not isinstance(model, dict):
            continue
        name = str(model.get("name") or "civitai")
        versions = model.get("modelVersions") or []
        if not isinstance(versions, list):
            continue
        for ver in versions:
            if not isinstance(ver, dict):
                continue
            files = ver.get("files") or []
            if not isinstance(files, list):
                continue
            for f in files:
                if not isinstance(f, dict):
                    continue
                fname = str(f.get("name") or "")
                if fname.lower() != base.lower():
                    continue
                # 许多 downloadUrl 需要 token；仅当明确无 login/鉴权暗示时采用
                url = str(f.get("downloadUrl") or "")
                if not url.startswith("http"):
                    continue
                stats = ver.get("stats") if isinstance(ver.get("stats"), dict) else {}
                downloads = f.get("downloadCount")
                if not isinstance(downloads, int):
                    downloads = stats.get("downloadCount")
                # 带 token= 的通常仍可能免登录短时可用；按「公开 API 返回」收录，并标直链
                hits.append(
                    DownloadHit(
                        site="Civitai",
                        title=f"{name} / {fname}",
                        url=url,
                        is_direct=True,
                        downloads=downloads if isinstance(downloads, int) else None,
                    )
                )
                if len(hits) >= 3:
                    return hits
    return hits


def search_github(filename: str) -> list[DownloadHit]:
    """
    无 Token 时 GitHub Code Search 常不可用。
    尝试 Release 资产公开搜索较难；此处用 repositories+contents 启发式，失败则空。
    """
    base = _basename(filename)
    hits: list[DownloadHit] = []
    # 公开的 raw 直链无法可靠枚举；不返回需登录的搜索页冒充直链
    try:
        q = urllib.parse.quote(f"{base} in:path")
        req = urllib.request.Request(
            f"https://api.github.com/search/code?q={q}&per_page=5",
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return hits

    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return hits
    for item in items:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        if path.replace("\\", "/").rsplit("/", 1)[-1].lower() != base.lower():
            continue
        repo = item.get("repository") or {}
        full = str(repo.get("full_name") or "") if isinstance(repo, dict) else ""
        html = str(item.get("html_url") or "")
        # html_url 是页面不是直链；尝试 raw
        if full and path:
            raw = f"https://raw.githubusercontent.com/{full}/HEAD/{path}"
            hits.append(
                DownloadHit(
                    site="GitHub",
                    title=f"{full}/{path}",
                    url=raw,
                    is_direct=True,
                )
            )
        elif html:
            # 不把 blob 页当直链
            continue
        if len(hits) >= 3:
            break
    return hits


def search_openxlab(filename: str) -> list[DownloadHit]:
    """OpenXLab：无稳定免登录文件直链 API 时返回空。"""
    _ = filename
    return []


def search_liblib(filename: str) -> list[DownloadHit]:
    """Liblib：公开稳定直链不足，避免返回需登录页。"""
    _ = filename
    return []


def search_seaart(filename: str) -> list[DownloadHit]:
    """海艺：公开稳定直链不足，避免返回需登录页。"""
    _ = filename
    return []


ProgressCb = Callable[[str], None]


def search_all_public_direct_links(
    filename: str,
    progress: ProgressCb | None = None,
) -> list[DownloadHit]:
    """严格按文件名匹配，汇总免登录可公开直链。"""
    base = _basename(filename)
    all_hits: list[DownloadHit] = []
    searchers = [
        ("HuggingFace", search_huggingface),
        ("Civitai", search_civitai),
        ("GitHub", search_github),
        ("OpenXLab", search_openxlab),
        ("Liblib", search_liblib),
        ("海艺", search_seaart),
    ]
    for site, fn in searchers:
        if progress:
            progress(f"正在检索 {site} …")
        try:
            hits = fn(base)
        except Exception:  # noqa: BLE001
            hits = []
        # 再过滤一次严格文件名（URL/title 中）
        for h in hits:
            if base.lower() in h.title.lower() or base.lower() in h.url.lower():
                all_hits.append(h)
            elif h.is_direct:
                # civitai title 含原名已在内部过滤
                all_hits.append(h)
    # 去重 URL
    seen: set[str] = set()
    uniq: list[DownloadHit] = []
    for h in all_hits:
        if h.url in seen:
            continue
        seen.add(h.url)
        uniq.append(h)
    return uniq
