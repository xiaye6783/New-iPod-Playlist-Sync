"""本地音视频格式转换与转换产物管理。"""

from __future__ import annotations

import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ipod_cli.discovery import human_size
from ipod_cli.lyrics import normalize_lyrics
from ipod_cli.media_tags import normalize_release_date, read_embedded_lyrics, write_media_tags
from ipod_cli.media_unlock.core import decrypt_bytes
from ipod_cli.media_unlock.sniff import sniff_audio
from ipod_cli.mediafile import read_pc_track
from ipod_cli.transcode import TRANSCODE_TIMEOUT_SECONDS, require_ffmpeg
from ipod_web.context import WebContext
from ipod_web.deps import get_ctx
from ipod_web.jobs import JobCancelled
from ipod_web.routes.library import _run_import

router = APIRouter(prefix="/api/conversions", tags=["格式转换"])
TargetFormat = Literal["mp3", "wav"]

ENCRYPTED_EXTENSIONS = frozenset(
    {".ncm", ".mgg", ".mflac", ".kgg", ".kgm", ".kgma"}
)
MEDIA_EXTENSIONS = frozenset(
    {
        ".mp3", ".m4a", ".m4b", ".aac", ".flac", ".wav", ".aif", ".aiff",
        ".ogg", ".oga", ".opus", ".ape", ".wv", ".wma", ".mpc", ".ncm", ".mp4",
        ".m4v", ".mov", ".avi", ".mkv", ".webm", ".mpeg", ".mpg", ".3gp",
    }
)
_tokens: dict[str, tuple[float, Path, frozenset[str]]] = {}


class ConvertRequest(BaseModel):
    paths: list[str] = Field(default_factory=list)
    target: TargetFormat = "mp3"
    sync_after: bool = False


class IdsRequest(BaseModel):
    ids: list[str] = Field(default_factory=list)
    preview_id: str = ""


class ItemEditRequest(BaseModel):
    id: str
    title: str = ""
    artist: str = ""
    album: str = ""
    release_date: str = ""
    lyrics: str = ""
    cover_path: str = ""


def _root(ctx: WebContext) -> Path:
    # 状态库通常位于 <应用数据>/.ncm/ncm.db；命令行自定义库也保持相邻存储。
    parent = ctx.store.path.parent
    base = parent.parent if parent.name == ".ncm" else parent
    return base / "converted"


def _safe_output(root: Path, item_id: str) -> Path:
    candidate = (root / item_id).resolve()
    resolved = root.resolve()
    if resolved not in candidate.parents:
        raise HTTPException(status_code=400, detail="转换文件路径超出应用数据目录。")
    return candidate


def _items(ctx: WebContext) -> list[dict[str, Any]]:
    root = _root(ctx)
    if not root.is_dir():
        return []
    rows = []
    for path in root.iterdir():
        if not path.is_file() or path.suffix.lower() not in {".mp3", ".wav"}:
            continue
        stat = path.stat()
        try:
            metadata = read_pc_track(path)
        except Exception:  # malformed metadata should not hide other conversions
            metadata = None
        rows.append(
            {
                "id": path.name,
                "name": path.name,
                "format": path.suffix[1:].upper(),
                "bytes": stat.st_size,
                "size_text": human_size(stat.st_size),
                "modified": stat.st_mtime,
                "path": str(path),
                "title": metadata.title if metadata else path.stem,
                "artist": metadata.artist if metadata else "",
                "album": metadata.album if metadata else "",
                "release_date": getattr(metadata, "release_date", "") if metadata else "",
                "lyrics": getattr(metadata, "lyrics", "") if metadata else "",
            }
        )
    return sorted(rows, key=lambda item: item["modified"], reverse=True)


def _validate_sources(paths: list[str]) -> list[Path]:
    if not paths:
        raise HTTPException(status_code=400, detail="没有选择要转换的文件。")
    sources = [Path(raw) for raw in paths]
    for source in sources:
        if not source.is_file():
            raise HTTPException(status_code=400, detail=f"文件不存在：{source}")
        suffix = source.suffix.lower()
        if suffix not in MEDIA_EXTENSIONS and suffix not in ENCRYPTED_EXTENSIONS:
            raise HTTPException(status_code=415, detail=f"不支持的音视频格式：{source.name}")
    return sources


@router.get("")
def list_conversions(ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    items = _items(ctx)
    try:
        ffmpeg = require_ffmpeg()
    except Exception as exc:  # noqa: BLE001
        ffmpeg, detail = "", str(exc)
    else:
        detail = ""
    return {
        "items": items,
        "count": len(items),
        "directory": str(_root(ctx)),
        "ffmpeg_available": bool(ffmpeg),
        "ffmpeg_detail": detail,
        "encrypted_formats": ["NCM", "MGG", "MFLAC", "KGG", "KGM", "KGMA"],
        "supported_formats": [
            "MP3", "M4A", "M4B", "AAC", "FLAC", "WAV", "AIFF", "OGG", "OPUS",
            "APE", "WMA", "NCM", "MP4", "M4V", "MOV", "AVI", "MKV", "WEBM",
            "MPEG", "MPG", "3GP",
        ],
    }


@router.put("/item")
def edit_conversion_item(
    payload: ItemEditRequest, ctx: WebContext = Depends(get_ctx)
) -> dict[str, Any]:
    root = _root(ctx)
    path = _safe_output(root, payload.id)
    if not path.is_file() or path.suffix.lower() not in {".mp3", ".wav"}:
        raise HTTPException(status_code=404, detail="找不到转换文件。")
    cover = Path(payload.cover_path).expanduser() if payload.cover_path.strip() else None
    if cover is not None and (not cover.is_file() or cover.suffix.lower() not in {".jpg", ".jpeg", ".png"}):
        raise HTTPException(status_code=400, detail="封面必须是存在的 JPG 或 PNG 文件。")
    try:
        release_date = normalize_release_date(payload.release_date)
        write_media_tags(path, title=payload.title.strip(), artist=payload.artist.strip(), album=payload.album.strip(), release_date=release_date, lyrics=payload.lyrics, cover_path=cover)
        if read_embedded_lyrics(path) != normalize_lyrics(payload.lyrics):
            raise ValueError("歌词写入后校验不一致，已取消保存。")
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "message": "转换文件信息已保存"}


@router.post("/preview")
def preview_conversion(
    payload: ConvertRequest, ctx: WebContext = Depends(get_ctx)
) -> dict[str, Any]:
    sources = _validate_sources(payload.paths)
    try:
        require_ffmpeg()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "count": len(sources),
        "target": payload.target.upper(),
        "bytes": sum(item.stat().st_size for item in sources),
        "size_text": human_size(sum(item.stat().st_size for item in sources)),
        "sync_after": payload.sync_after,
        "items": [{"name": item.name, "format": item.suffix[1:].upper()} for item in sources],
    }


@router.post("")
def convert(payload: ConvertRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    sources = _validate_sources(payload.paths)
    try:
        require_ffmpeg()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    job = ctx.jobs.submit(
        "convert_media",
        f"转换 {len(sources)} 个文件为 {payload.target.upper()}",
        lambda handle: _run_convert(ctx, handle, sources, payload.target, payload.sync_after),
        title_key="jobTitleConvertFiles",
        title_args={"count": len(sources), "format": payload.target.upper()},
    )
    return {"job_id": job.id, "message": "已加入队列：格式转换"}


def _destination(root: Path, source: Path, target: TargetFormat) -> Path:
    candidate = root / f"{source.stem}.{target}"
    if not candidate.exists():
        return candidate
    return root / f"{source.stem}-{uuid.uuid4().hex[:8]}.{target}"


def _decoded_source(source: Path, temporary_root: Path) -> Path:
    """Decode an encrypted local container and return a temporary audio file."""
    try:
        result = decrypt_bytes(source.read_bytes(), source.suffix)
    except Exception as exc:  # noqa: BLE001 - malformed user files must be isolated
        suffix = source.suffix[1:].upper()
        detail = str(exc).strip() or "无法识别文件内容"
        if source.suffix.lower() in {".mgg", ".mflac", ".kgg"}:
            raise RuntimeError(
                f"{suffix} 解包失败：{detail}。此文件可能未内嵌解密密钥，"
                "需要原下载设备或账号保存的本地密钥。"
            ) from exc
        raise RuntimeError(f"{suffix} 解包失败：{detail}") from exc

    extension = sniff_audio(result.data) or result.ext
    if not extension:
        suffix = source.suffix[1:].upper()
        hint = (
            "；此文件可能未内嵌解密密钥，需要原下载设备或账号保存的本地密钥"
            if source.suffix.lower() in {".mgg", ".mflac", ".kgg"}
            else ""
        )
        raise RuntimeError(f"{suffix} 解包后未识别到有效音频{hint}")
    decoded = temporary_root / f"{uuid.uuid4().hex}{extension}"
    decoded.write_bytes(result.data)
    return decoded


def _run_convert(
    ctx: WebContext,
    handle,
    sources: list[Path],
    target: TargetFormat,
    sync_after: bool,
) -> dict[str, Any]:
    ffmpeg = require_ffmpeg()
    root = _root(ctx)
    root.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    failures: list[tuple[str, str]] = []
    handle.stage("转换文件", len(sources))
    with tempfile.TemporaryDirectory(prefix="ipod-convert-") as temporary:
        temporary_root = Path(temporary)
        for index, source in enumerate(sources, 1):
            handle.on_file(index, len(sources), source.name, "downloading")
            handle.progress(f"正在转换 {index}/{len(sources)}：{source.name}")
            output = _destination(root, source, target)
            try:
                ffmpeg_source = (
                    _decoded_source(source, temporary_root)
                    if source.suffix.lower() in ENCRYPTED_EXTENSIONS
                    else source
                )
                codec = (
                    ["-c:a", "libmp3lame", "-q:a", "2"]
                    if target == "mp3"
                    else ["-c:a", "pcm_s16le"]
                )
                command = [
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-i", str(ffmpeg_source), "-vn", "-map_metadata", "0", *codec,
                    str(output),
                ]
                process_ref: list[subprocess.Popen[str] | None] = [None]
                process_lock = threading.Lock()

                def stop_process(
                    process_ref: list[subprocess.Popen[str] | None] = process_ref,
                    process_lock: threading.Lock = process_lock,
                ) -> None:
                    with process_lock:
                        current = process_ref[0]
                        if current is None or current.poll() is not None:
                            return
                        try:
                            current.terminate()
                        except OSError:
                            pass

                # Keep the small ``subprocess.run`` seam used by callers that
                # inject a fake transcoder.  A real executable always uses
                # Popen so cancellation can terminate it immediately.
                if not Path(command[0]).is_file():
                    result = subprocess.run(
                        command,
                        capture_output=True,
                        text=True,
                        timeout=TRANSCODE_TIMEOUT_SECONDS,
                        check=False,
                    )
                else:
                    process = subprocess.Popen(
                        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        text=True, encoding="utf-8", errors="replace",
                    )
                    process_ref[0] = process
                    handle.register_cancel_callback(stop_process)
                    try:
                        stdout, stderr = process.communicate(timeout=TRANSCODE_TIMEOUT_SECONDS)
                    except subprocess.TimeoutExpired:
                        process.terminate()
                        try:
                            stdout, stderr = process.communicate(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            stdout, stderr = process.communicate()
                        raise
                    finally:
                        handle.unregister_cancel_callback(stop_process)
                    result = subprocess.CompletedProcess(
                        command, process.returncode, stdout=stdout, stderr=stderr
                    )
                handle.check_cancelled()
                if result.returncode or not output.is_file() or output.stat().st_size == 0:
                    tail = " / ".join((result.stderr or "").strip().splitlines()[-3:])
                    raise RuntimeError(f"FFmpeg 转码失败：{tail or result.returncode}")
            except JobCancelled:
                output.unlink(missing_ok=True)
                raise
            except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
                output.unlink(missing_ok=True)
                reason = str(exc).strip() or type(exc).__name__
                failures.append((source.name, reason))
                handle.on_file(
                    index, len(sources), source.name, "failed", reason=reason
                )
                handle.log(f"转换失败：{source.name} —— {reason}", level="error")
                continue
            outputs.append(output)
            handle.on_file(
                index, len(sources), source.name, "done", size=output.stat().st_size
            )
            handle.log(f"转换完成：{source.name} → {output.name}")

    if failures and not outputs:
        raise RuntimeError(f"全部 {len(failures)} 个文件转换失败，请查看逐项原因。")

    sync_result = None
    if sync_after and outputs:
        sync_result = _run_import(ctx, handle, [str(path) for path in outputs])
    return {
        "converted": len(outputs),
        "failed": len(failures),
        "outputs": [str(path) for path in outputs],
        "sync": sync_result,
    }


@router.post("/delete/preview")
def delete_preview(payload: IdsRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    wanted = frozenset(payload.ids)
    if not wanted:
        raise HTTPException(status_code=400, detail="没有选中转换文件。")
    root = _root(ctx)
    files = [_safe_output(root, item) for item in wanted]
    if any(not path.is_file() for path in files):
        raise HTTPException(status_code=404, detail="部分转换文件已不存在，请刷新后重试。")
    token = uuid.uuid4().hex
    _tokens[token] = (time.monotonic(), root.resolve(), wanted)
    total = sum(path.stat().st_size for path in files)
    return {"preview_id": token, "count": len(files), "bytes": total, "size_text": human_size(total)}


@router.post("/sync")
def sync(payload: IdsRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    wanted = frozenset(payload.ids)
    if not wanted:
        raise HTTPException(status_code=400, detail="没有选中要同步的转换文件。")
    root = _root(ctx)
    files = [_safe_output(root, item) for item in wanted]
    if any(not path.is_file() or path.suffix.lower() not in {".mp3", ".wav"} for path in files):
        raise HTTPException(status_code=404, detail="部分转换文件已不存在，请刷新后重试。")
    job = ctx.jobs.submit(
        "sync_conversions",
        f"同步 {len(files)} 个转换文件到 iPod",
        lambda handle: _run_import(ctx, handle, [str(path) for path in files]),
        title_key="jobTitleSyncConverted",
        title_args={"count": len(files)},
    )
    return {"job_id": job.id}


@router.post("/delete")
def delete(payload: IdsRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    root = _root(ctx).resolve()
    entry = _tokens.pop(payload.preview_id, None)
    if entry is None or time.monotonic() - entry[0] > 600 or entry[1] != root or entry[2] != frozenset(payload.ids):
        raise HTTPException(status_code=409, detail="删除预览已失效，请重新预览确认。")
    job = ctx.jobs.submit(
        "delete_conversions",
        f"删除 {len(payload.ids)} 个转换文件",
        lambda handle: _run_delete(ctx, handle, payload.ids),
        title_key="jobTitleDeleteConverted",
        title_args={"count": len(payload.ids)},
    )
    return {"job_id": job.id}


def _run_delete(ctx: WebContext, handle, ids: list[str]) -> dict[str, Any]:
    root = _root(ctx)
    removed = 0
    for item_id in ids:
        path = _safe_output(root, item_id)
        if path.is_file():
            path.unlink()
            removed += 1
            handle.log(f"已删除：{path.name}")
    return {"removed": removed}


@router.post("/sync")
def sync_outputs(payload: IdsRequest, ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    root = _root(ctx)
    if not payload.ids:
        raise HTTPException(status_code=400, detail="没有选中要同步的转换文件。")
    files = [_safe_output(root, item) for item in payload.ids]
    if any(not path.is_file() for path in files):
        raise HTTPException(status_code=404, detail="部分转换文件已不存在，请刷新后重试。")
    job = ctx.jobs.submit(
        "sync_conversions",
        f"同步 {len(files)} 个转换文件到 iPod",
        lambda handle: _run_import(ctx, handle, [str(path) for path in files]),
    )
    return {"job_id": job.id}
