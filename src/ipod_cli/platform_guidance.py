"""面向用户的桌面系统提示。"""

from __future__ import annotations

import sys


def mount_example() -> str:
    if sys.platform == "win32":
        return "D:\\"
    if sys.platform == "darwin":
        return "/Volumes/IPOD"
    return "/media/IPOD"


def connection_guidance() -> str:
    if sys.platform == "win32":
        return (
            "请确认数据线连接正常、iPod 已解锁，并能在文件资源管理器的“此电脑”中"
            "看到它；如果 iTunes 或 Apple Devices 正在同步，请等待同步完成后重试。"
        )
    if sys.platform == "darwin":
        return (
            "请确认数据线连接正常、iPod 已解锁，并能在 Finder 侧边栏的“位置”中"
            "看到它；如果 Finder 或 Music（音乐）正在同步，请等待同步完成后重试。"
        )
    return "请确认数据线连接正常、iPod 已解锁，并已正确挂载；如果正在同步，请等待完成后重试。"


def initialization_guidance() -> str:
    if sys.platform == "win32":
        return "请先用 iTunes 或 Apple Devices 对这台 iPod 完成一次初始化/同步。"
    if sys.platform == "darwin":
        return "请先用 Finder 或 Music（音乐）对这台 iPod 完成一次初始化/同步。"
    return "请先用受支持的设备管理工具对这台 iPod 完成一次初始化/同步。"


def restore_guidance() -> str:
    if sys.platform == "win32":
        return "用 iTunes 或 Apple Devices 的“恢复 iPod”"
    if sys.platform == "darwin":
        return "用 Finder 或 iTunes 的“恢复 iPod”"
    return "用受支持的设备管理工具恢复 iPod"


__all__ = [
    "connection_guidance",
    "initialization_guidance",
    "mount_example",
    "restore_guidance",
]
