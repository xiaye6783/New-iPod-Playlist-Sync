"""QQ 音乐账号：扫码登录、切换、移除。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ipod_cli.qqmusic.login import run_qq_login
from ipod_web.context import WebContext
from ipod_web.deps import get_ctx
from ipod_web.login import LoginSession

router = APIRouter(prefix="/api/qqmusic/account", tags=["QQ 音乐账号"])
QR_READY_WAIT = 20.0


class AccountRequest(BaseModel):
    uid: int


@router.get("/login")
def login_state(with_image: bool = False, ctx: WebContext = Depends(get_ctx)):
    if ctx.qq_login is None:
        return {
            "session_id": "", "state": "idle", "message": "未在登录",
            "finished": True, "request_count": 0, "account": None,
            "image_base64": "",
        }
    return ctx.qq_login.as_dict(with_image=with_image)


@router.post("/login")
def login_start(ctx: WebContext = Depends(get_ctx)) -> dict[str, Any]:
    if ctx.qq_login is not None and not ctx.qq_login.finished:
        ctx.qq_login.ready.wait(timeout=QR_READY_WAIT)
        return ctx.qq_login.as_dict(with_image=True)
    session = LoginSession()
    ctx.qq_login = session
    job = ctx.jobs.submit(
        "qqmusic_login", "QQ 音乐扫码登录",
        lambda handle: run_qq_login(ctx, handle, session),
        title_key="jobTitleQqMusicLogin",
    )
    session.job_id = job.id
    if not session.ready.wait(timeout=QR_READY_WAIT):
        raise HTTPException(status_code=503, detail="获取 QQ 音乐二维码超时，请检查网络后重试")
    if session.state == "failed":
        raise HTTPException(status_code=502, detail=session.message)
    return session.as_dict(with_image=True)


@router.post("/login/cancel")
def login_cancel(ctx: WebContext = Depends(get_ctx)):
    if ctx.qq_login is None or ctx.qq_login.finished:
        return {"ok": False, "message": "当前没有进行中的登录"}
    ok = ctx.jobs.cancel(ctx.qq_login.job_id)
    return {"ok": ok, "message": "已取消登录" if ok else "登录已经结束了"}


@router.get("/list")
def list_accounts(ctx: WebContext = Depends(get_ctx)):
    active = ctx.qq_store.active_account()
    active_uid = active.uid if active else 0
    return {
        "active_uid": active_uid,
        "accounts": [
            {
                "uid": item.uid, "nickname": item.nickname,
                "vip": bool(item.vip_type), "active": item.uid == active_uid,
            }
            for item in ctx.qq_store.list_accounts()
        ],
    }


@router.post("/use")
def use_account(payload: AccountRequest, ctx: WebContext = Depends(get_ctx)):
    account = ctx.qq_store.get_account(payload.uid)
    if account is None:
        raise HTTPException(status_code=404, detail=f"没有 QQ 音乐账号 {payload.uid}")
    ctx.qq_store.set_active_uid(account.uid)
    ctx.qq_context().invalidate_playlists()
    return {"ok": True, "message": f"已切换到 {account.nickname}", "uid": account.uid, "nickname": account.nickname}


@router.post("/remove")
def remove_account(payload: AccountRequest, ctx: WebContext = Depends(get_ctx)):
    account = ctx.qq_store.get_account(payload.uid)
    if account is None:
        raise HTTPException(status_code=404, detail=f"没有 QQ 音乐账号 {payload.uid}")
    active = ctx.qq_store.active_account()
    was_active = active is not None and active.uid == payload.uid
    ctx.qq_store.remove_account(payload.uid)
    if was_active:
        ctx.qq_store.set_active_uid(None)
    ctx.qq_context().invalidate_playlists()
    return {"ok": True, "message": f"已移除 {account.nickname}", "was_active": was_active}
