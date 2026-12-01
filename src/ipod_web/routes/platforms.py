"""音乐平台的本地登录状态摘要。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from ipod_web.context import WebContext
from ipod_web.deps import get_ctx

router = APIRouter(prefix="/api/platforms", tags=["音乐平台"])


@router.get("/status")
def platform_status(ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    netease = ctx.store.active_account()
    qqmusic = ctx.qq_store.active_account()
    return {
        "platforms": {
            "netease": {
                "logged_in": netease is not None,
                "nickname": getattr(netease, "nickname", "") if netease else "",
                "vip": bool(getattr(netease, "vip", False)) if netease else False,
            },
            "qqmusic": {
                "logged_in": qqmusic is not None,
                "nickname": getattr(qqmusic, "nickname", "") if qqmusic else "",
                "vip": bool(getattr(qqmusic, "vip", False)) if qqmusic else False,
            },
        }
    }
