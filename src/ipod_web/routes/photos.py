"""iPod 照片目录管理。

经典 iPod 的 Photo Database 二进制格式需要按机型验证，不能把普通文件复制
到 Photos 后假装照片菜单已经识别。因此本路由只管理设备上的媒体文件，并在
返回值中明确说明这一边界；Photo Database 写入器准备好后可在这里替换存储层。
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from iopenpod.device import copy_file_low_load
from iopenpod.device.capabilities import capabilities_for_family_gen
from ipod_cli.discovery import DeviceNotFoundError, human_size
from ipod_web.context import WebContext
from ipod_web.deps import get_ctx

router = APIRouter(prefix="/api/photos", tags=["iPod 相册"])
MediaKind = Literal["photo", "video"]
MEDIA_EXTENSIONS = {
    "photo": frozenset(
        {
            ".jpg",
            ".jpeg",
            ".png",
            ".gif",
            ".heic",
            ".tif",
            ".tiff",
            ".bmp",
        }
    ),
    "video": frozenset({".mp4", ".m4v", ".mov", ".avi"}),
}
PHOTO_ROOT = Path("Photos")
_tokens: dict[str, tuple[float, Path, MediaKind, frozenset[str]]] = {}
_hash_cache: dict[tuple[str, int, int], str] = {}
_hash_cache_lock = threading.Lock()
_HASH_CACHE_LIMIT = 4096
_MEDIA_CACHE: dict[tuple[str, MediaKind], tuple[float, list[dict[str, Any]]]] = {}
_MEDIA_CACHE_LOCK = threading.Lock()
_MEDIA_CACHE_SECONDS = 3.0


class PathsRequest(BaseModel):
    kind: MediaKind
    paths: list[str] = Field(default_factory=list)
    conflict_policy: Literal["skip", "replace"] = "skip"


class DeleteRequest(BaseModel):
    kind: MediaKind
    ids: list[str] = Field(default_factory=list)
    preview_id: str = ""


def _device(ctx: WebContext):
    try:
        return ctx.device()
    except DeviceNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _capabilities(device) -> dict[str, dict[str, Any]]:
    caps = capabilities_for_family_gen(
        device.family,
        device.generation,
        capacity=device.capacity,
        model_number=device.model_number,
    )
    identity = device.display_name or device.model_number or "当前 iPod"
    if caps is None:
        reason = "无法确认当前 iPod 的具体型号，为保护设备，已停用此功能。"
        return {
            "photo": {"supported": False, "state": "unknown", "reason": reason,
                      "reason_key": "mediaCapabilityUnknown", "reason_args": {}},
            "video": {"supported": False, "state": "unknown", "reason": reason,
                      "reason_key": "mediaCapabilityUnknown", "reason_args": {}},
        }

    return {
        "photo": {
            "supported": caps.supports_photo,
            "state": "supported" if caps.supports_photo else "unsupported",
            "reason": "" if caps.supports_photo else f"{identity} 不支持照片显示。",
            "reason_key": "" if caps.supports_photo else "mediaUnsupportedPhoto",
            "reason_args": {} if caps.supports_photo else {"identity": identity},
        },
        "video": {
            "supported": caps.supports_video,
            "state": "supported" if caps.supports_video else "unsupported",
            "reason": "" if caps.supports_video else f"{identity} 不支持视频播放。",
            "reason_key": "" if caps.supports_video else "mediaUnsupportedVideo",
            "reason_args": {} if caps.supports_video else {"identity": identity},
        },
    }


def _ensure_supported(device, kind: MediaKind) -> None:
    capability = _capabilities(device)[kind]
    if not capability["supported"]:
        raise HTTPException(status_code=409, detail=capability["reason"])


def _media(root: Path, kind: MediaKind, *, with_hash: bool = False) -> list[dict[str, Any]]:
    cache_key = (str(root.resolve()), kind)
    if not with_hash:
        with _MEDIA_CACHE_LOCK:
            cached = _MEDIA_CACHE.get(cache_key)
            if cached is not None and time.monotonic() - cached[0] < _MEDIA_CACHE_SECONDS:
                return [dict(item) for item in cached[1]]
    folder = root / PHOTO_ROOT
    if not folder.is_dir():
        return []
    rows = []
    for path in folder.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in MEDIA_EXTENSIONS[kind]:
            continue
        stat = path.stat()
        rel = path.relative_to(root).as_posix()
        rows.append(
            {
                "id": rel,
                "name": path.name,
                "kind": "照片" if kind == "photo" else "视频",
                "media_kind": kind,
                "size": stat.st_size,
                "size_text": human_size(stat.st_size),
                "modified": stat.st_mtime,
                "path": str(path.resolve()),
            }
        )
        if with_hash:
            rows[-1]["sha256"] = _sha256(path)
    rows = sorted(rows, key=lambda row: row["name"].casefold())
    if not with_hash:
        with _MEDIA_CACHE_LOCK:
            _MEDIA_CACHE[cache_key] = (time.monotonic(), [dict(item) for item in rows])
    return rows


def _invalidate_media_cache(root: Path) -> None:
    prefix = str(root.resolve())
    with _MEDIA_CACHE_LOCK:
        for key in [key for key in _MEDIA_CACHE if key[0] == prefix]:
            _MEDIA_CACHE.pop(key, None)


def _sha256(path: Path) -> str:
    stat = path.stat()
    key = (str(path.resolve()), stat.st_size, stat.st_mtime_ns)
    with _hash_cache_lock:
        cached = _hash_cache.get(key)
    if cached is not None:
        return cached
    digest = hashlib.sha256()
    with path.open("rb", buffering=256 * 1024) as stream:
        advice = getattr(os, "POSIX_FADV_NOREUSE", None)
        if advice is not None and hasattr(os, "posix_fadvise"):
            try:
                os.posix_fadvise(stream.fileno(), 0, 0, advice)
            except OSError:
                pass
        for chunk in iter(lambda: stream.read(256 * 1024), b""):
            digest.update(chunk)
    result = digest.hexdigest()
    with _hash_cache_lock:
        if len(_hash_cache) >= _HASH_CACHE_LIMIT:
            _hash_cache.pop(next(iter(_hash_cache)))
        _hash_cache[key] = result
    return result


def _safe_path(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    base = (root / PHOTO_ROOT).resolve()
    if base not in candidate.parents:
        raise HTTPException(status_code=400, detail="照片路径不在 iPod 的 Photos 目录内")
    return candidate


@router.get("")
def list_photos(
    kind: MediaKind = "photo",
    ctx: WebContext = Depends(get_ctx),
) -> dict[str, Any]:
    device = _device(ctx)
    root = Path(device.root)
    items = _media(root, kind)
    return {
        "items": items,
        "total": len(items),
        "kind": kind,
        "capabilities": _capabilities(device),
        "photo_database": False,
        "note": "当前仅管理 Photos 目录中的文件；尚未写入经典 iPod 的相册数据库。",
        "note_key": "photosDirectoryNote",
    }


@router.post("/import/preview")
def import_preview(payload: PathsRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device, payload.kind)
    if not payload.paths:
        raise HTTPException(status_code=400, detail=f"没有选择{_kind_label(payload.kind)}")
    files = [Path(item) for item in payload.paths]
    invalid = [str(path) for path in files if not path.is_file() or path.suffix.lower() not in MEDIA_EXTENSIONS[payload.kind]]
    if invalid:
        raise HTTPException(
            status_code=400,
            detail=f"有不支持的{_kind_label(payload.kind)}文件：{invalid[0]}",
        )
    total = sum(path.stat().st_size for path in files)
    existing = _media(Path(device.root), payload.kind)
    by_name = {item["name"].casefold(): item for item in existing}
    by_size: dict[int, list[dict[str, Any]]] = {}
    for item in existing:
        by_size.setdefault(int(item["size"]), []).append(item)
    conflicts = []
    for path in files:
        digest = _sha256(path)
        current = by_name.get(path.name.casefold())
        if current is None:
            for candidate in by_size.get(path.stat().st_size, []):
                candidate["sha256"] = _sha256(Path(candidate["path"]))
                if candidate["sha256"] == digest:
                    current = candidate
                    break
        if current:
            if "sha256" not in current:
                current["sha256"] = _sha256(Path(current["path"]))
            conflicts.append({"path": str(path), "name": path.name, "existing": current["id"],
                              "same_content": current["sha256"] == digest,
                              "reason": "内容相同" if current["sha256"] == digest else "文件名相同"})
    return {"count": len(files), "bytes": total, "size_text": human_size(total), "fits": total <= device.free_bytes,
            "conflicts": conflicts, "note": "确认后复制到 iPod/Photos；不会伪造 Photo Database。"}


@router.post("/import")
def do_import(payload: PathsRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device, payload.kind)
    if not payload.paths:
        raise HTTPException(status_code=400, detail=f"没有选择{_kind_label(payload.kind)}")
    label = _kind_label(payload.kind)
    job = ctx.jobs.submit(
        f"{payload.kind}_import",
        f"导入 {len(payload.paths)} 个{label}",
        lambda handle: _run_import(ctx, handle, payload.kind, payload.paths, payload.conflict_policy),
        title_key="jobTitleImportPhotos" if payload.kind == "photo" else "jobTitleImportVideos",
        title_args={"count": len(payload.paths)},
    )
    return {"ok": True, "job_id": job.id}


def _kind_label(kind: MediaKind) -> str:
    return "照片" if kind == "photo" else "视频"


def _run_import(ctx: WebContext, handle, kind: MediaKind, paths: list[str], conflict_policy: str = "skip") -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device, kind)
    root = Path(device.root)
    target = root / PHOTO_ROOT / "Imported" / ("Photos" if kind == "photo" else "Videos")
    target.mkdir(parents=True, exist_ok=True)
    existing_items = _media(root, kind, with_hash=False)
    existing = {item["name"].casefold(): item for item in existing_items}
    existing_size: dict[int, list[dict[str, Any]]] = {}
    for item in existing_items:
        existing_size.setdefault(int(item["size"]), []).append(item)
    copied = 0
    handle.stage(f"导入{_kind_label(kind)}", len(paths))
    for index, raw in enumerate(paths, 1):
        source = Path(raw)
        if not source.is_file() or source.suffix.lower() not in MEDIA_EXTENSIONS[kind]:
            handle.log(f"跳过不支持的文件：{source.name}", level="warn")
            continue
        destination = target / source.name
        conflict = existing.get(source.name.casefold())
        if conflict is None:
            digest = _sha256(source)
            for candidate in existing_size.get(source.stat().st_size, []):
                candidate_hash = candidate.get("sha256") or _sha256(Path(candidate["path"]))
                candidate["sha256"] = candidate_hash
                if candidate_hash == digest:
                    conflict = candidate
                    break
        if conflict:
            if conflict_policy != "replace":
                handle.log(f"跳过冲突文件：{source.name}")
                handle.on_item(index, len(paths))
                continue
            old = _safe_path(root, conflict["id"])
            if old.is_file():
                old.unlink()
        elif destination.exists():
            if conflict_policy != "replace":
                handle.log(f"跳过冲突文件：{source.name}")
                handle.on_item(index, len(paths))
                continue
            destination.unlink()
        copy_file_low_load(source, destination)
        copied += 1
        handle.progress(f"正在复制 {index}/{len(paths)}：{source.name}")
        handle.on_item(index, len(paths))
    _invalidate_media_cache(root)
    return {"copied": copied, "photo_database": False}


@router.post("/delete/preview")
def delete_preview(payload: DeleteRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device, payload.kind)
    root = Path(device.root)
    wanted = list(dict.fromkeys(payload.ids))
    if not wanted:
        raise HTTPException(status_code=400, detail=f"没有选中{_kind_label(payload.kind)}")
    items = []
    for item in _media(root, payload.kind):
        if item["id"] in wanted:
            items.append(item)
    if len(items) != len(wanted):
        raise HTTPException(status_code=404, detail="部分文件已不存在，请刷新后重试")
    token = uuid.uuid4().hex
    _tokens[token] = (time.monotonic(), root.resolve(), payload.kind, frozenset(wanted))
    return {"preview_id": token, "count": len(items), "bytes": sum(item["size"] for item in items), "size_text": human_size(sum(item["size"] for item in items)), "items": items}


@router.post("/delete")
def do_delete(payload: DeleteRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    entry = _tokens.pop(payload.preview_id, None)
    device = _device(ctx)
    _ensure_supported(device, payload.kind)
    root = Path(device.root).resolve()
    if entry is None or time.monotonic() - entry[0] > 600 or entry[1] != root or entry[2] != payload.kind or entry[3] != frozenset(payload.ids):
        raise HTTPException(status_code=409, detail="删除预览已失效，请重新预览确认")
    label = _kind_label(payload.kind)
    job = ctx.jobs.submit(
        f"{payload.kind}_delete", f"删除 {len(payload.ids)} 个{label}",
        lambda handle: _run_delete(ctx, handle, payload.ids),
        title_key="jobTitleDeletePhotos" if payload.kind == "photo" else "jobTitleDeleteVideos",
        title_args={"count": len(payload.ids)},
    )
    return {"ok": True, "job_id": job.id}


def _run_delete(ctx: WebContext, handle, ids: list[str]) -> dict[str, Any]:
    root = Path(_device(ctx).root)
    removed = 0
    for relative in ids:
        path = _safe_path(root, relative)
        if path.is_file():
            path.unlink()
            removed += 1
            handle.log(f"已删除：{path.name}")
    _invalidate_media_cache(root)
    return {"removed": removed}
