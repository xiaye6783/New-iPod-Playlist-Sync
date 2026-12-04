"""状态、设备信息（含就绪探测）。"""

from __future__ import annotations

import ntpath
import os
import plistlib
import re
import subprocess
import sys
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ipod_cli.dbwrite import build_track_infos, write_library
from ipod_cli.discovery import DeviceNotFoundError, human_size
from ipod_cli.platform_guidance import connection_guidance, initialization_guidance
from ipod_web.context import WebContext
from ipod_web.deps import get_ctx
from ipod_web.jobs import Job

router = APIRouter(prefix="/api", tags=["状态"])


class RenameDeviceRequest(BaseModel):
    name: str = ""


def _diskutil_info(target: str) -> dict[str, Any] | None:
    """读取 diskutil plist；设备已消失或无法查询时返回 None。"""
    try:
        completed = subprocess.run(
            ["/usr/sbin/diskutil", "info", "-plist", target],
            capture_output=True,
            timeout=5,
            check=False,
        )
        if completed.returncode != 0 or not completed.stdout:
            return None
        value = plistlib.loads(completed.stdout)
        return value if isinstance(value, dict) else None
    except (OSError, subprocess.TimeoutExpired, plistlib.InvalidFileException):
        return None


def _whole_disk_identifier(info: dict[str, Any]) -> str:
    parent = str(info.get("ParentWholeDisk") or "").strip()
    device = str(info.get("DeviceIdentifier") or "").strip()
    if parent:
        return parent
    if info.get("WholeDisk") is True:
        return device
    return ""


def _is_mounted(mount_point: str, device_identifier: str) -> bool:
    """查询真实挂载状态；不能用 /Volumes 目录是否仍存在判断。"""
    target = f"/dev/{device_identifier}" if device_identifier else mount_point
    info = _diskutil_info(target)
    if info is not None:
        return info.get("Mounted") is True
    return os.path.ismount(mount_point)


def _eject_macos(mount_point: str) -> None:
    info = _diskutil_info(mount_point) or {}
    device_identifier = str(info.get("DeviceIdentifier") or "").strip()
    whole_disk = _whole_disk_identifier(info)
    eject_target = f"/dev/{whole_disk}" if whole_disk else mount_point

    try:
        unmount = subprocess.run(
            ["/usr/sbin/diskutil", "unmountDisk", eject_target],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail=f"弹出 iPod 失败：{exc}") from exc

    if unmount.returncode != 0 and _is_mounted(mount_point, device_identifier):
        detail = (unmount.stderr or unmount.stdout).strip() or "系统未提供具体原因"
        raise HTTPException(status_code=409, detail=f"无法卸载 iPod：{detail}")

    try:
        result = subprocess.run(
            ["/usr/sbin/diskutil", "eject", eject_target],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(status_code=500, detail=f"弹出 iPod 失败：{exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip() or "系统未提供具体原因"
        raise HTTPException(status_code=409, detail=f"无法弹出 iPod：{detail}")

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and _is_mounted(mount_point, device_identifier):
        time.sleep(0.1)
    if _is_mounted(mount_point, device_identifier):
        raise HTTPException(status_code=409, detail="系统尚未完成卸载，请稍后重试。")


def _windows_drive_present(drive: str) -> bool:
    return os.path.exists(f"{drive}\\")


def _eject_windows(mount_point: str) -> None:
    drive = ntpath.splitdrive(mount_point)[0].upper()
    if re.fullmatch(r"[A-Z]:", drive) is None:
        raise HTTPException(status_code=400, detail=f"无法识别 iPod 盘符：{mount_point}")

    script = (
        f"$drive = '{drive}'; "
        "$shell = New-Object -ComObject Shell.Application; "
        "$item = $shell.Namespace(17).ParseName($drive); "
        "if ($null -eq $item) { throw '找不到可弹出的设备' }; "
        "$item.InvokeVerb('Eject'); Start-Sleep -Milliseconds 300"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=20, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(status_code=500, detail=f"弹出 iPod 失败：{exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip() or "Windows 未提供具体原因"
        raise HTTPException(status_code=409, detail=f"Windows 无法安全弹出 iPod：{detail}")

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and _windows_drive_present(drive):
        time.sleep(0.2)
    if _windows_drive_present(drive):
        raise HTTPException(
            status_code=409,
            detail="Windows 尚未完成弹出。请关闭正在访问 iPod 的资源管理器、iTunes 或 Apple Devices 后重试。",
        )


@router.post("/device/eject")
def eject_device(request: Request) -> dict[str, Any]:
    """在 Windows/macOS 上安全弹出 iPod，写入作业存在时拒绝执行。"""
    ctx = get_ctx(request)
    if ctx.jobs.has_work:
        running = ctx.jobs.running_job
        activity = f"“{running.title}”" if running is not None else "排队作业"
        raise HTTPException(
            status_code=409,
            detail=f"当前仍有{activity}未完成，请到“进度”中等待或取消后再弹出 iPod。",
        )
    if sys.platform not in {"darwin", "win32"}:
        raise HTTPException(status_code=501, detail="当前系统不支持从软件中弹出 iPod。")

    snapshot = ctx.device_snapshot()
    found = snapshot.device
    if found is None:
        found = _device_or_none(ctx)
    if found is None:
        raise HTTPException(status_code=404, detail="未检测到可弹出的 iPod。")

    mount_point = str(found.root)
    with ctx.device_operation():
        if sys.platform == "win32":
            _eject_windows(mount_point)
        else:
            _eject_macos(mount_point)

    ctx.invalidate_library()
    ctx.invalidate_device(disconnected=True)
    return {"ok": True, "message": "iPod 已安全弹出，可以拔出数据线。"}


def _job_brief(job: Job | None) -> dict[str, Any] | None:
    if job is None:
        return None
    return {
        "id": job.id,
        "title": job.title,
        "title_key": job.title_key,
        "title_args": dict(job.title_args),
        "state": job.state,
        "state_text": job.to_dict()["state_text"],
        "percent": round(job.percent, 1),
    }


def _duration_text(total_ms: int) -> str:
    """毫秒 → "7 小时 52 分"。界面直接用，省得前端各写一套。"""
    if total_ms <= 0:
        return "0 分"
    minutes = int(total_ms / 60000)
    hours, mins = divmod(minutes, 60)
    if hours:
        return f"{hours} 小时 {mins} 分"
    return f"{mins} 分"


def _device_or_none(ctx: WebContext):
    """找设备。找不到返回 None，**不抛异常**——状态条上"没插设备"是常态。"""
    try:
        # 测试和宿主集成会在实例上注入 device()；保留这条注入边界。
        # 正常运行则用 connected_device()，这样尚无 iTunesDB 的设备也能显示。
        if "device" in vars(ctx):
            return ctx.device()
        return ctx.connected_device()
    except DeviceNotFoundError:
        return None


# ──────────────────────────────────────────────────────────────────────
# 就绪探测
# ──────────────────────────────────────────────────────────────────────


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    """就绪探测。Flutter 启动后端后轮询这个，通了才进主界面。

    **故意做成极轻量**：不读设备、不碰网络。启动期设备可能还没插，
    那时候也该让界面起来（否则用户看到的是"启动失败"而不是"没插 iPod"）。
    """
    import time as _time

    ctx = get_ctx(request)
    return {
        "status": "ok",
        "message": "后端就绪",
        "uptime_seconds": round(_time.time() - ctx.started_at, 1),
    }


# ──────────────────────────────────────────────────────────────────────
# 顶部状态条
# ──────────────────────────────────────────────────────────────────────


@router.get("/status")
def status(request: Request) -> dict[str, Any]:
    """一屏看全：设备 / 账号 / 网易云服务 / 作业队列。"""
    ctx = get_ctx(request)

    snapshot = ctx.device_snapshot()
    device = snapshot.device
    if snapshot.scanning:
        ipod = {
            "connected": False,
            "detecting": True,
            "name": "",
            "tracks": 0,
            "free_text": "",
            "hint": "正在后台检测 iPod，应用其他功能仍可正常使用。",
        }
    elif device is None:
        ipod: dict[str, Any] = {
            "connected": False,
            "detecting": False,
            "name": "",
            "tracks": 0,
            "free_text": "",
            "hint": snapshot.error or connection_guidance(),
        }
    else:
        if not device.has_database:
            ipod = {
                "connected": True,
                "detecting": False,
                "name": device.display_name,
                "tracks": 0,
                "free_text": device.free_text,
                "hint": f"已识别 iPod，但还没有音乐数据库。{initialization_guidance()}",
            }
        else:
            # Never parse iTunesDB from the 3-second status poll.  The settings
            # and library pages load it explicitly; status uses the last cache.
            library = ctx.cached_library()
            ipod = {
                "connected": True,
                "detecting": False,
                "name": library.ipod_name if library is not None else device.display_name,
                "tracks": len(library.tracks) if library is not None else 0,
                "free_text": device.free_text,
                "hint": "正在读取音乐数据库，请打开 iPod 音乐管理查看详细内容。"
                if library is None else "",
            }

    service = ctx.netease_service()
    running = ctx.jobs.running_job

    return {
        "ipod": ipod,
        "account": ctx.account_summary(),
        "netease_service": {
            "reachable": service.reachable,
            "base_url": service.base_url,
            "detail": service.detail,
        },
        "jobs": {
            "running": _job_brief(running),
            "queued": ctx.jobs.queued_count,
            "has_work": ctx.jobs.has_work,
        },
    }


# ──────────────────────────────────────────────────────────────────────
# 设备信息（设置页那组卡片）
# ──────────────────────────────────────────────────────────────────────


def _identity(found, name: str) -> dict[str, Any]:
    """把发现结果转成接口字段，并兼容旧扫描器/测试替身。"""
    return {
        "name": name,
        "model_number": getattr(found, "model_number", ""),
        "display_name": getattr(found, "display_name", ""),
        "family": getattr(found, "family", ""),
        "generation": getattr(found, "generation", ""),
        "capacity": getattr(found, "capacity", ""),
        "color": getattr(found, "color", ""),
        "serial": getattr(found, "serial", ""),
        "firewire_guid": getattr(found, "firewire_guid", ""),
        "checksum": getattr(found, "checksum", ""),
        "firmware": getattr(found, "firmware", ""),
        "filesystem": getattr(found, "filesystem", ""),
        "disk_format": getattr(found, "format_label", ""),
        "mount_point": str(found.root),
        "is_supported": getattr(found, "is_supported", False),
        "battery_percent": getattr(found, "battery_percent", None),
        "battery_status": getattr(found, "battery_status", "unknown"),
    }


@router.get("/device")
def device_info(request: Request) -> dict[str, Any]:
    """设备详情：型号 / 序列号 / 存储 / 内容统计。

    ``editable_fields`` 明确标出哪些能改——**这是有意的区分**：
    设备名存在 iTunesDB 的主播放列表标题里，可以改；而序列号、
    FireWire GUID 来自 ``Device/SysInfo``，是硬件信息，改不了。
    不标清楚的话用户会以为都能改，然后找不到入口。
    """
    ctx = get_ctx(request)

    found = _device_or_none(ctx)
    if found is None:
        return {
            "connected": False,
            "error": "未检测到 iPod",
            "hint": connection_guidance(),
        }

    if not getattr(found, "has_database", True):
        used_bytes = max(found.total_bytes - found.free_bytes, 0)
        return {
            "connected": True,
            "error": "已识别 iPod，但尚未初始化音乐数据库",
            "hint": f"{initialization_guidance()}完成后回到本软件刷新。",
            "identity": _identity(found, found.display_name),
            "storage": {
                "total_bytes": found.total_bytes,
                "used_bytes": used_bytes,
                "free_bytes": found.free_bytes,
                "music_bytes": 0,
                "total_text": found.total_text,
                "used_text": human_size(used_bytes),
                "free_text": found.free_text,
                "music_text": "0 B",
                "used_percent": (round(used_bytes / found.total_bytes * 100, 1) if found.total_bytes else 0.0),
            },
            "editable_fields": [],
        }

    try:
        library = ctx.library()
    except Exception as exc:  # noqa: BLE001
        return {
            "connected": True,
            "error": f"设备在，但数据库读不出来：{exc}",
            "hint": "可以用 `ipod verify` 看详细诊断，或者从备份还原。",
        }

    summary = library.summary()
    used_bytes = max(found.total_bytes - found.free_bytes, 0)
    music_bytes = int(summary.get("total_bytes", 0))

    # 主播放列表的标题就是设备名，别把它当普通列表列出来
    names = [title for title in (str(p.get("Title") or "") for p in library.playlists) if title and title != library.ipod_name]

    return {
        "connected": True,
        "identity": _identity(found, library.ipod_name),
        "storage": {
            "total_bytes": found.total_bytes,
            "used_bytes": used_bytes,
            "free_bytes": found.free_bytes,
            "music_bytes": music_bytes,
            "total_text": found.total_text,
            "used_text": human_size(used_bytes),
            "free_text": found.free_text,
            "music_text": human_size(music_bytes),
            "used_percent": (round(used_bytes / found.total_bytes * 100, 1) if found.total_bytes else 0.0),
        },
        "content": {
            "tracks": int(summary.get("track_count", 0)),
            "albums": int(summary.get("album_count", 0)),
            "artists": int(summary.get("artist_count", 0)),
            "playlists": len(names),
            "playlist_names": names,
            "total_ms": int(summary.get("total_ms", 0)),
            "duration_text": _duration_text(int(summary.get("total_ms", 0))),
        },
        # 可改的字段只有设备名。其余是硬件信息。
        "editable_fields": ["name"],
    }


def _run_rename_device(ctx: WebContext, handle, name: str) -> dict[str, Any]:
    """在串行作业中安全重写主播放列表名称。"""
    device = ctx.device()
    library = ctx.library(force=True)
    track_infos, skipped = build_track_infos(library.track_dicts, progress=handle.log)
    if not track_infos:
        raise RuntimeError("设备上没有可写入的曲目，无法安全修改 iPod 名称。")

    result = write_library(
        device,
        library,
        track_infos,
        progress=handle.log,
        pc_file_paths=None,
        master_playlist_name_override=name,
    )
    ctx.invalidate_library()
    verified_name = ctx.library(force=True).ipod_name
    if verified_name != name:
        raise RuntimeError(f"数据库已写入，但读回的设备名是「{verified_name}」，与目标名称不一致。")
    return {
        "name": verified_name,
        "track_count": result.track_count,
        "skipped": skipped,
        "verified": result.verified,
        "verification_note": result.verification_note,
    }


@router.put("/device/name")
def rename_device(body: RenameDeviceRequest, request: Request) -> dict[str, Any]:
    """修改 iPod 名称；实际写入始终进入全局串行作业队列。"""
    ctx = get_ctx(request)
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="iPod 名称不能为空。")
    if len(name) > 120:
        raise HTTPException(status_code=400, detail="iPod 名称不能超过 120 个字符。")

    try:
        device = ctx.device()
        library = ctx.library()
    except DeviceNotFoundError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=f"设备数据库无法读取：{exc}") from exc
    if not device.has_database:
        raise HTTPException(status_code=409, detail="设备尚未初始化音乐数据库，不能改名。")
    if library.ipod_name == name:
        return {"job_id": "", "message": "iPod 名称没有变化。"}

    job = ctx.jobs.submit(
        "rename_device",
        f"修改 iPod 名称为「{name}」",
        lambda handle: _run_rename_device(ctx, handle, name),
    )
    return {"job_id": job.id, "message": "已加入队列。"}
