"""经典 iPod 的通讯录、日历/待办和 Notes 文件管理。"""

from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from iopenpod.device.capabilities import capabilities_for_family_gen
from iopenpod.device.durability import durable_replace, flush_written_file, open_unique_sibling_temp
from ipod_cli.discovery import DeviceNotFoundError, human_size
from ipod_web.context import WebContext
from ipod_web.deps import get_ctx

router = APIRouter(prefix="/api/device-content", tags=["iPod 个人信息"])
ContentKind = Literal["contacts", "calendars", "tasks", "notes"]
FOLDERS = {"contacts": "Contacts", "calendars": "Calendars", "tasks": "Calendars", "notes": "Notes"}
EXTENSIONS = {"contacts": ".vcf", "calendars": ".ics", "tasks": ".ics", "notes": ".txt"}
_tokens: dict[str, tuple[float, Path, ContentKind, frozenset[str]]] = {}


class ImportRequest(BaseModel):
    kind: ContentKind
    paths: list[str] = Field(default_factory=list)


class NoteRequest(BaseModel):
    title: str = ""
    content: str = ""


class EditRequest(BaseModel):
    kind: ContentKind
    item_id: str
    content: str = ""
    name: str = ""


class DeleteRequest(BaseModel):
    kind: ContentKind
    ids: list[str] = Field(default_factory=list)
    preview_id: str = ""


def _device(ctx: WebContext):
    try:
        return ctx.device()
    except DeviceNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _supported(device) -> tuple[bool, str]:
    caps = capabilities_for_family_gen(
        device.family, device.generation, capacity=device.capacity,
        model_number=device.model_number,
    )
    if caps is None:
        return False, "无法确认当前 iPod 的具体型号，为保护设备，已停用个人信息写入。"
    if not caps.has_screen:
        return False, "当前 iPod 没有屏幕，无法使用通讯录、日历和备忘录。"
    return True, ""


def _ensure_supported(device) -> None:
    supported, reason = _supported(device)
    if not supported:
        raise HTTPException(status_code=409, detail=reason)


def _validate_import_paths(kind: ContentKind, paths: list[str]) -> list[Path]:
    if not paths:
        raise HTTPException(status_code=400, detail="没有选择文件。")
    expected = EXTENSIONS[kind]
    files = [Path(raw) for raw in paths]
    if any(not path.is_file() or path.suffix.lower() != expected for path in files):
        raise HTTPException(status_code=400, detail=f"请选择 {expected} 格式文件。")
    return files


def _files(root: Path, kind: ContentKind) -> list[dict[str, Any]]:
    folder = root / FOLDERS[kind]
    if not folder.is_dir():
        return []
    rows = []
    for path in folder.iterdir():
        if not path.is_file() or path.suffix.lower() != EXTENSIONS[kind]:
            continue
        if kind in {"calendars", "tasks"}:
            text = _read_text(path)
            marker = "VTODO" if kind == "tasks" else "VEVENT"
            if marker not in text:
                continue
        stat = path.stat()
        rows.append({
            "id": f"{FOLDERS[kind]}/{path.name}", "name": path.name,
            "bytes": stat.st_size, "size_text": human_size(stat.st_size),
            "modified": stat.st_mtime,
        })
    return sorted(rows, key=lambda row: row["name"].casefold())


def _read_text(path: Path) -> str:
    """Read the text formats used by classic iPod personal information."""
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "utf-16-le", "utf-16-be"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _encoded_text(kind: ContentKind, text: str) -> bytes:
    """Use the BOM and line endings expected by iPod firmware."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if kind in {"contacts", "calendars", "tasks"}:
        text = text.replace("\n", "\r\n")
    return text.encode("utf-8-sig")


def _write_text(path: Path, kind: ContentKind, text: str) -> None:
    temp_path, temp_file = open_unique_sibling_temp(path, mode="w+b")
    try:
        temp_file.write(_encoded_text(kind, text))
        flush_written_file(temp_file)
        temp_file.close()
        durable_replace(temp_path, path)
    except Exception:
        try:
            temp_file.close()
        except Exception:
            pass
        temp_path.unlink(missing_ok=True)
        raise


def _safe_content_name(kind: ContentKind, raw: str, fallback: str) -> str:
    """Normalize a user-selected personal-info filename to one flat filename."""
    value = (raw or fallback).strip().replace("/", "_").replace("\\", "_")
    value = "".join(char for char in value if ord(char) >= 32 and char not in {"\x7f", ":"})
    extension = EXTENSIONS[kind]
    stem = Path(value).stem.strip(" .")
    if not stem or stem in {".", ".."}:
        raise HTTPException(status_code=400, detail="文件名不能为空。")
    return f"{stem[:120]}{extension}"


def _safe_path(root: Path, kind: ContentKind, item_id: str) -> Path:
    candidate = (root / item_id).resolve()
    base = (root / FOLDERS[kind]).resolve()
    if base not in candidate.parents:
        raise HTTPException(status_code=400, detail="个人信息文件路径无效。")
    return candidate


@router.get("")
def list_content(ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    supported, reason = _supported(device)
    root = Path(device.root)
    return {
        "supported": supported,
        "reason": reason,
        "items": {kind: _files(root, kind) for kind in FOLDERS},
        "note": "文件会写入 iPod 的标准磁盘目录；是否显示在原生菜单取决于型号和固件。",
    }


@router.post("/import/preview")
def import_preview(payload: ImportRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    files = _validate_import_paths(payload.kind, payload.paths)
    total = sum(path.stat().st_size for path in files)
    return {"count": len(files), "bytes": total, "size_text": human_size(total)}


@router.post("/import")
def import_content(payload: ImportRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    _validate_import_paths(payload.kind, payload.paths)
    job = ctx.jobs.submit(
        "import_device_content", f"导入 {len(payload.paths)} 个个人信息文件",
        lambda handle: _run_import(ctx, handle, payload.kind, payload.paths),
    )
    return {"job_id": job.id}


def _run_import(ctx: WebContext, handle, kind: ContentKind, paths: list[str]) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    target = Path(device.root) / FOLDERS[kind]
    target.mkdir(parents=True, exist_ok=True)
    copied = 0
    handle.stage("导入个人信息文件", len(paths))
    for index, raw in enumerate(paths, 1):
        source = Path(raw)
        if not source.is_file() or source.suffix.lower() != EXTENSIONS[kind]:
            continue
        destination = target / source.name
        if destination.exists():
            destination = target / f"{source.stem}-{uuid.uuid4().hex[:8]}{source.suffix.lower()}"
        handle.check_cancelled()
        _write_text(destination, kind, _read_text(source))
        copied += 1
        handle.progress(f"正在写入 {index}/{len(paths)}：{source.name}")
        handle.on_item(index, len(paths))
    return {"copied": copied}


@router.post("/notes")
def create_note(payload: NoteRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    title = payload.title.strip()
    if not title or not payload.content.strip():
        raise HTTPException(status_code=400, detail="备忘录标题和内容不能为空。")
    job = ctx.jobs.submit(
        "create_note", f"创建备忘录「{title}」",
        lambda handle: _run_create_note(ctx, handle, title, payload.content),
    )
    return {"job_id": job.id}


def _run_create_note(ctx: WebContext, handle, title: str, content: str) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    folder = Path(device.root) / "Notes"
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w\u4e00-\u9fff -]+", "_", title).strip()[:80] or "备忘录"
    path = folder / f"{safe}.txt"
    if path.exists():
        path = folder / f"{safe}-{uuid.uuid4().hex[:8]}.txt"
    _write_text(path, "notes", content)
    handle.log(f"已创建：{path.name}")
    return {"path": str(path)}


@router.get("/item")
def read_content_item(
    kind: ContentKind, item_id: str, ctx: WebContext = Depends(get_ctx)
) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    path = _safe_path(Path(device.root).resolve(), kind, item_id)
    if not path.is_file() or path.suffix.lower() != EXTENSIONS[kind]:
        raise HTTPException(status_code=404, detail="个人信息文件不存在。")
    return {"kind": kind, "id": item_id, "name": path.name, "content": _read_text(path)}


@router.post("/edit")
def edit_content(payload: EditRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    root = Path(device.root).resolve()
    path = _safe_path(root, payload.kind, payload.item_id)
    if not path.is_file() or path.suffix.lower() != EXTENSIONS[payload.kind]:
        raise HTTPException(status_code=404, detail="个人信息文件不存在。")
    if not payload.content.strip():
        raise HTTPException(status_code=400, detail="内容不能为空。")
    filename = _safe_content_name(payload.kind, payload.name, path.name)
    target = path.parent / filename
    if target != path and target.exists():
        raise HTTPException(status_code=409, detail="目标文件名已存在，请换一个名称。")
    job = ctx.jobs.submit(
        "edit_device_content", f"编辑{payload.kind}文件「{filename}」",
        lambda handle: _run_edit(ctx, handle, payload.kind, path, target, payload.content),
    )
    return {"job_id": job.id}


def _run_edit(ctx, handle, kind: ContentKind, path: Path, target: Path, content: str) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    if not path.is_file() or path.suffix.lower() != EXTENSIONS[kind]:
        raise FileNotFoundError(path.name)
    _write_text(path, kind, content)
    if target != path:
        path.replace(target)
    handle.log(f"已保存：{target.name}")
    return {"path": str(target), "id": f"{FOLDERS[kind]}/{target.name}", "name": target.name}


@router.post("/delete/preview")
def delete_preview(payload: DeleteRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    wanted = frozenset(payload.ids)
    if not wanted:
        raise HTTPException(status_code=400, detail="没有选中文件。")
    root = Path(device.root).resolve()
    files = [_safe_path(root, payload.kind, item) for item in wanted]
    if any(not path.is_file() for path in files):
        raise HTTPException(status_code=404, detail="部分文件已不存在，请刷新后重试。")
    token = uuid.uuid4().hex
    _tokens[token] = (time.monotonic(), root, payload.kind, wanted)
    total = sum(path.stat().st_size for path in files)
    return {"preview_id": token, "count": len(files), "size_text": human_size(total)}


@router.post("/delete")
def delete_content(payload: DeleteRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    device = _device(ctx)
    _ensure_supported(device)
    root = Path(device.root).resolve()
    entry = _tokens.pop(payload.preview_id, None)
    if entry is None or time.monotonic() - entry[0] > 600 or entry[1] != root or entry[2] != payload.kind or entry[3] != frozenset(payload.ids):
        raise HTTPException(status_code=409, detail="删除预览已失效，请重新预览确认。")
    job = ctx.jobs.submit(
        "delete_device_content", f"删除 {len(payload.ids)} 个个人信息文件",
        lambda handle: _run_delete(ctx, handle, payload.kind, payload.ids),
    )
    return {"job_id": job.id}


def _run_delete(ctx: WebContext, handle, kind: ContentKind, ids: list[str]) -> dict[str, Any]:
    root = Path(_device(ctx).root)
    removed = 0
    for item_id in ids:
        path = _safe_path(root, kind, item_id)
        if path.is_file():
            path.unlink()
            removed += 1
            handle.log(f"已删除：{path.name}")
    return {"removed": removed}
