"""找到并识别 iPod Classic。

刻意只做**基于文件系统**的识别：扫描挂载点 → 看有没有 iPod_Control →
读 SysInfo 拿型号 → 查能力表。不碰 USB VPD / IOCTL / 注册表那套硬件探测，
所以既不需要额外依赖，也不会因为驱动差异在你机器上失灵。
"""

from __future__ import annotations

import ctypes
import os
import plistlib
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from iopenpod.device import (
    DeviceInfo,
    detect_checksum_type,
    get_current_device_for_path,
    read_sysinfo,
    set_current_device,
)
from iopenpod.device.checksum import ChecksumType
from iopenpod.device.lookup import extract_model_number, get_model_info

from .platform_guidance import connection_guidance, initialization_guidance, mount_example

ITUNES_SUBDIR = Path("iPod_Control") / "iTunes"
SYSINFO_SUBPATH = Path("iPod_Control") / "Device" / "SysInfo"

# 认得出的数据库文件名（Classic 用未压缩的 iTunesDB）
DATABASE_FILENAMES = ("iTunesDB", "iTunesCDB")


class DeviceNotFoundError(RuntimeError):
    """找不到 iPod。"""


@dataclass
class IpodDevice:
    """一台已识别的 iPod。"""

    root: Path
    mount_name: str
    db_path: Path | None

    model_number: str = ""
    family: str = ""
    generation: str = ""
    capacity: str = ""
    color: str = ""
    serial: str = ""
    firewire_guid: str = ""
    checksum: str = ""
    firmware: str = ""
    filesystem: str = ""
    format_label: str = "未知格式"

    total_bytes: int = 0
    free_bytes: int = 0
    battery_percent: int | None = None
    battery_status: str = "设备未提供"

    @property
    def display_name(self) -> str:
        """给人看的中文友好名称。"""
        parts = [self.family or "iPod"]
        if self.generation:
            parts.append(self.generation)
        if self.capacity:
            parts.append(self.capacity)
        if self.color:
            parts.append(self.color)
        return " ".join(parts)

    @property
    def is_classic(self) -> bool:
        return "Classic" in self.family

    @property
    def is_supported(self) -> bool:
        """Classic 全代走 HASH58，是本工具验证过的路径。"""
        return self.is_classic and self.checksum == "HASH58"

    @property
    def has_database(self) -> bool:
        """Whether the iPod has a usable music database yet."""
        return self.db_path is not None

    @property
    def free_text(self) -> str:
        return human_size(self.free_bytes)

    @property
    def total_text(self) -> str:
        return human_size(self.total_bytes)

    @property
    def used_text(self) -> str:
        return human_size(max(self.total_bytes - self.free_bytes, 0))

    # ── 与 vendored 内核的桥接 ────────────────────────────────────────
    def to_device_info(self) -> DeviceInfo:
        """构造内核认识的 ``DeviceInfo``。

        vendored 的封面 / 能力查询代码都通过 ``get_current_device_for_path``
        取设备，所以写库前必须把它注册进去，否则内核会认为"设备未知"而
        拒绝写封面（宁可不写也不猜错格式，这个设计是对的）。
        """
        info = DeviceInfo(path=str(self.root), mount_name=self.mount_name)
        info.model_number = self.model_number
        info.model_family = self.family
        info.generation = self.generation
        info.capacity = self.capacity
        info.color = self.color
        info.serial = self.serial
        info.firewire_guid = self.firewire_guid
        info.identification_method = "sysinfo"

        try:
            info.checksum_type = (
                int(ChecksumType[self.checksum])
                if self.checksum in ChecksumType.__members__
                else 99
            )
        except Exception:
            info.checksum_type = 99

        try:
            info.disk_size_gb = self.total_bytes / (1000 ** 3)
            info.free_space_gb = self.free_bytes / (1000 ** 3)
        except Exception:
            pass

        # 记录字段来源，避免内核把我们的值当成"猜测值"而触发重新探测
        for field in (
            "model_number", "model_family", "generation", "capacity",
            "color", "serial", "firewire_guid",
        ):
            if getattr(info, field, ""):
                info._field_sources[field] = "SysInfo"

        return info

    def activate(self) -> DeviceInfo:
        """把本设备注册为当前活动设备，供内核查询能力与封面格式。

        **幂等**：已经注册过同一台就直接返回，不重复写。

        不幂等的代价实测过：界面状态条每 3 秒轮询一次，每次轮询拿到设备
        就注册一遍，日志里刷出一大串

          Device stored: iPod Classic 6th Gen (MB029) ...

        那份日志正是出问题时「导出诊断记录」给人看的——每 3 秒一条噪音，
        真线索就被淹了。
        """
        current = get_current_device_for_path(str(self.root))
        if current is not None:
            return current

        info = self.to_device_info()
        set_current_device(info)
        return info


def human_size(num_bytes: int) -> str:
    """字节数转人类可读（十进制单位，跟厂商标称一致）。"""
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1000 or unit == "TB":
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1000
    return f"{size:.1f} TB"


def classify_disk_format(filesystem: str) -> str:
    """把系统返回的文件系统名称归为界面需要的两类。"""
    normalized = filesystem.strip().lower()
    if not normalized:
        return "未知格式"
    mac_markers = ("hfs", "apfs", "mac os extended")
    if any(marker in normalized for marker in mac_markers):
        return "MacOS 格式"
    return "Windows 格式"


def _macos_filesystem(mount: Path) -> str:
    """用 diskutil 的 plist 输出读取卷格式，避免解析本地化文本。"""
    try:
        completed = subprocess.run(
            ["diskutil", "info", "-plist", str(mount)],
            capture_output=True,
            check=False,
            timeout=5,
        )
        if completed.returncode != 0 or not completed.stdout:
            return ""
        info = plistlib.loads(completed.stdout)
    except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException):
        return ""
    for key in ("FilesystemName", "FilesystemType", "FileSystemPersonality"):
        value = str(info.get(key) or "").strip()
        if value:
            return value
    return ""


def _windows_filesystem(mount: Path) -> str:
    """通过 Win32 卷接口读取 FAT32/exFAT/NTFS 等文件系统名称。"""
    try:
        buffer = ctypes.create_unicode_buffer(64)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(  # type: ignore[attr-defined]
            str(mount), None, 0, None, None, None, buffer, len(buffer)
        )
        return buffer.value if ok else ""
    except Exception:
        return ""


def probe_filesystem(mount: Path, fallback: str = "") -> tuple[str, str]:
    """返回（原始文件系统名，面向用户的格式分类）。"""
    filesystem = ""
    if sys.platform == "darwin":
        filesystem = _macos_filesystem(mount)
    elif sys.platform == "win32":
        filesystem = _windows_filesystem(mount)
    filesystem = filesystem or fallback.strip()
    return filesystem, classify_disk_format(filesystem)


def _int_percent(value: object) -> int | None:
    """把 IOKit 中可能是整数或字符串的电量值收敛到 0..100。"""
    if isinstance(value, bool):
        return None
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= 100 else None


def _walk_plist(value: object):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_plist(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_plist(child)


def probe_macos_battery(serial: str) -> tuple[int | None, str]:
    """从 macOS I/O Registry 读取 USB iPod 报告的实时电量。

    部分经典 iPod 在磁盘模式下不发布电池属性。此时返回明确的不可用状态，
    不能用存储容量、连接时长等数据猜一个百分比。
    """
    if sys.platform != "darwin":
        return None, "仅 macOS 可读取"
    try:
        completed = subprocess.run(
            ["ioreg", "-a", "-r", "-l", "-c", "IOUSBHostDevice"],
            capture_output=True,
            check=False,
            timeout=5,
        )
        if completed.returncode != 0 or not completed.stdout:
            return None, "设备未提供"
        registry = plistlib.loads(completed.stdout)
    except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException):
        return None, "设备未提供"

    wanted = re.sub(r"\s+", "", serial).casefold()
    candidates: list[dict] = []
    for node in _walk_plist(registry):
        node_serial = str(
            node.get("USB Serial Number")
            or node.get("kUSBSerialNumberString")
            or node.get("Serial Number")
            or ""
        )
        compact = re.sub(r"\s+", "", node_serial).casefold()
        name = str(node.get("USB Product Name") or node.get("IORegistryEntryName") or "")
        if (wanted and compact == wanted) or (not wanted and "ipod" in name.casefold()):
            candidates.append(node)

    keys = (
        "BatteryCurrentCapacity",
        "CurrentCapacity",
        "BatteryPercent",
        "BatteryLevel",
        "BatteryCharge",
    )
    for node in candidates:
        for nested in _walk_plist(node):
            for key in keys:
                percent = _int_percent(nested.get(key))
                if percent is not None:
                    return percent, "实时读取"
    return None, "设备未提供"


# ──────────────────────────────────────────────────────────────────────
# 挂载点枚举
# ──────────────────────────────────────────────────────────────────────

def _windows_drive_roots() -> list[Path]:
    """用 GetLogicalDrives 枚举盘符。

    比逐个试 A:\\~Z:\\ 快得多——不存在的盘符不会触发软驱/网络盘超时。
    """
    try:
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()  # type: ignore[attr-defined]
    except Exception:
        return []
    roots = []
    for index in range(26):
        if bitmask & (1 << index):
            roots.append(Path(f"{chr(ord('A') + index)}:\\"))
    return roots


def _posix_mount_roots() -> list[Path]:
    """macOS 看 /Volumes，Linux 看几个常见挂载父目录。

    macOS 走文件系统不需要额外权限（unlike IOKit probing）。
    """
    roots: list[Path] = []
    if sys.platform == "darwin":
        roots.append(Path("/Volumes"))
    else:
        for parent in ("/media", "/run/media", "/mnt"):
            if os.path.isdir(parent):
                roots.append(Path(parent))
        # Linux 可能把 iPod 挂在 /media/<user>/<label>
        for parent in list(roots):
            if parent.name in {"media", "run"} or str(parent).startswith("/run/media"):
                try:
                    for user_dir in parent.iterdir():
                        if user_dir.is_dir():
                            roots.append(user_dir)
                except OSError:
                    pass
    return roots


def iter_candidate_mounts() -> list[Path]:
    """返回所有可能挂着 iPod 的根路径。"""
    candidates: list[Path] = []

    if sys.platform == "win32":
        candidates.extend(_windows_drive_roots())
    else:
        for parent in _posix_mount_roots():
            if _looks_like_ipod_root(parent):
                candidates.append(parent)
            else:
                try:
                    for child in sorted(parent.iterdir()):
                        if child.is_dir():
                            candidates.append(child)
                except OSError:
                    continue

    # 去重，保持顺序
    seen: set[str] = set()
    unique: list[Path] = []
    for path in candidates:
        key = str(path).lower()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def _looks_like_ipod_root(path: Path) -> bool:
    """路径下是否有 iPod_Control 目录。"""
    try:
        return (path / "iPod_Control").is_dir()
    except OSError:
        return False


def _find_database(root: Path) -> Path | None:
    itunes_dir = root / ITUNES_SUBDIR
    for name in DATABASE_FILENAMES:
        candidate = itunes_dir / name
        try:
            if candidate.is_file() and candidate.stat().st_size > 0:
                return candidate
        except OSError:
            continue
    return None


# ──────────────────────────────────────────────────────────────────────
# 设备识别
# ──────────────────────────────────────────────────────────────────────

def probe_mount(mount: Path) -> IpodDevice | None:
    """检查一个挂载点是不是 iPod。是就返回识别结果，不是就返回 None。"""
    if not _looks_like_ipod_root(mount):
        return None

    db_path = _find_database(mount)
    sysinfo_path = mount / SYSINFO_SUBPATH
    if not sysinfo_path.is_file():
        # 没有 SysInfo 也没有数据库时，无法把普通磁盘和 iPod 区分开。
        return None

    device = IpodDevice(
        root=mount,
        mount_name=str(mount),
        db_path=db_path,
    )

    # ── SysInfo → 型号 ────────────────────────────────────────────────
    try:
        sysinfo = read_sysinfo(str(mount))
    except (FileNotFoundError, OSError):
        sysinfo = {}

    device.serial = str(sysinfo.get("pszSerialNumber") or sysinfo.get("SerialNumber") or "")
    device.firewire_guid = str(sysinfo.get("FirewireGuid") or "")
    device.firmware = str(
        sysinfo.get("visibleBuildID")
        or sysinfo.get("VisibleBuildID")
        or sysinfo.get("BuildID")
        or sysinfo.get("FirmwareVersion")
        or ""
    )
    fallback_format = str(
        sysinfo.get("VolumeFormat")
        or sysinfo.get("reported_volume_format")
        or ""
    )
    device.filesystem, device.format_label = probe_filesystem(
        mount, fallback=fallback_format
    )

    raw_model = str(sysinfo.get("ModelNumStr") or "")
    model_number = extract_model_number(raw_model) if raw_model else None
    if model_number:
        device.model_number = model_number
        info = get_model_info(model_number)
        if info:
            family, generation, capacity, color = info
            device.family = family
            device.generation = generation
            device.capacity = capacity
            device.color = color

    # ── 签名方案 ─────────────────────────────────────────────────────
    try:
        device.checksum = detect_checksum_type(str(mount)).name
    except Exception:
        device.checksum = "UNKNOWN"

    # ── 容量 ─────────────────────────────────────────────────────────
    try:
        usage = shutil.disk_usage(str(mount))
        device.total_bytes = usage.total
        device.free_bytes = usage.free
    except OSError:
        pass

    device.battery_percent, device.battery_status = probe_macos_battery(
        device.serial
    )

    return device


def find_ipods() -> list[IpodDevice]:
    """扫描所有挂载点，返回找到的 iPod。"""
    found: list[IpodDevice] = []
    for mount in iter_candidate_mounts():
        device = probe_mount(mount)
        if device is not None:
            found.append(device)
    return found


def require_connected_ipod(path: str | Path | None = None) -> IpodDevice:
    """解析已连接的 iPod，即使设备尚未生成音乐数据库。

    路径不合法／找不到／有多台却没说用哪台时，抛出带中文说明的错误。
    """
    if path is not None:
        root = Path(str(path)).expanduser()
        if not root.exists():
            raise DeviceNotFoundError(f"路径不存在：{root}")
        if not _looks_like_ipod_root(root):
            raise DeviceNotFoundError(
                f"这个路径不像 iPod 根目录：{root}\n"
                f"  期望在里面能找到 iPod_Control 文件夹。\n"
                f"  请指向 iPod 的挂载点（例如 {mount_example()}）。"
            )
        device = probe_mount(root)
        if device is None:
            raise DeviceNotFoundError(
                f"这个路径包含 iPod_Control，但缺少可识别的 SysInfo：{root}\n"
                f"  请确认指向 iPod 根目录，而不是 iPod_Control 子目录。"
            )
        return device

    devices = find_ipods()
    if not devices:
        raise DeviceNotFoundError(
            f"没有找到 iPod。{connection_guidance()}\n"
            f"也可以用 --ipod 指定挂载点，例如：--ipod {mount_example()}"
        )
    if len(devices) > 1:
        listing = "\n".join(f"    {d.mount_name}  ({d.display_name})" for d in devices)
        raise DeviceNotFoundError(
            f"找到多台 iPod，请用 --ipod 指定要用哪一台：\n{listing}"
        )
    return devices[0]


def require_ipod(path: str | Path | None = None) -> IpodDevice:
    """返回已有音乐数据库、可供读写操作使用的 iPod。"""
    device = require_connected_ipod(path)
    if not device.has_database:
        raise DeviceNotFoundError(
            f"已识别到 iPod（{device.display_name}），但设备上还没有 iTunesDB。\n"
            f"  {initialization_guidance()}生成音乐数据库后再使用本工具。"
        )
    return device


def describe(device: IpodDevice) -> str:
    """输出一段中文设备描述。"""
    lines = [
        f"设备      : {device.display_name}",
        f"挂载点    : {device.mount_name}",
    ]
    if device.model_number:
        lines.append(f"型号      : {device.model_number}")
    if device.serial:
        lines.append(f"序列号    : {device.serial}")
    if device.firewire_guid:
        lines.append(f"FireWire  : {device.firewire_guid}")
    lines.append(f"签名方案  : {device.checksum}")
    if device.total_bytes:
        lines.append(
            f"容量      : {device.used_text} 已用 / {device.total_text} 共 "
            f"（剩余 {device.free_text}）"
        )
    return "\n".join(lines)
