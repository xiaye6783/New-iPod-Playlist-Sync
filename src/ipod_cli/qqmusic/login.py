"""QQ 音乐扫码登录作业。"""

from __future__ import annotations

import asyncio
import json
import threading

from qqmusic_api import Client
from qqmusic_api.models.login import QRCodeLoginEvents, QRLoginType
from qqmusic_api.modules.login_utils import QRCodeLoginSession

from ipod_web.jobs import JobCancelled
from ipod_web.login import LoginSession


def run_qq_login(ctx, handle, session: LoginSession) -> dict:
    loop = asyncio.new_event_loop()
    task_ref: list[asyncio.Task | None] = [None]
    task_lock = threading.Lock()

    def stop_async_login() -> None:
        with task_lock:
            task = task_ref[0]
        if task is not None and not task.done():
            loop.call_soon_threadsafe(task.cancel)

    handle.register_cancel_callback(stop_async_login)
    try:
        asyncio.set_event_loop(loop)
        task = loop.create_task(_run(ctx, handle, session))
        with task_lock:
            task_ref[0] = task
        return loop.run_until_complete(task)
    except asyncio.CancelledError:
        session.state = "cancelled"
        session.message = "已取消登录"
        raise JobCancelled from None
    except JobCancelled:
        session.state = "cancelled"
        session.message = "已取消登录"
        raise
    except Exception as exc:
        session.state = "failed"
        session.message = f"QQ 音乐登录失败：{exc}"
        session.ready.set()
        handle.log(session.message, level="error")
        return {"ok": False, "error": str(exc)}
    finally:
        handle.unregister_cancel_callback(stop_async_login)
        with task_lock:
            task_ref[0] = None
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()


async def _run(ctx, handle, session: LoginSession) -> dict:
    async with Client(max_concurrency=1) as api:
        login = QRCodeLoginSession(
            api.login, QRLoginType.QQ, interval=1.5, timeout_seconds=180
        )
        qr = await login.get_qrcode()
        session.image = qr.data
        session.state = "waiting"
        session.message = "等待扫码…"
        session.ready.set()
        handle.log("QQ 音乐二维码已生成，等待用户扫码")

        async for result in login.iter_events():
            handle.check_cancelled()
            session.request_count += 1
            if result.event == QRCodeLoginEvents.SCAN:
                session.state = "waiting"
                session.message = "等待扫码…"
            elif result.event == QRCodeLoginEvents.CONF:
                session.state = "scanned"
                session.message = "已扫描，请在手机 QQ 上确认"
            elif result.event == QRCodeLoginEvents.REFUSE:
                session.state = "failed"
                session.message = "已拒绝登录，请重新扫码"
                return {"ok": False, "error": "用户拒绝"}
            elif result.event == QRCodeLoginEvents.TIMEOUT:
                session.state = "expired"
                session.message = "二维码已过期，请重新获取"
                return {"ok": False, "error": "二维码过期"}
            elif result.event == QRCodeLoginEvents.DONE:
                credential = result.credential
                if credential is None or not credential.is_valid():
                    raise RuntimeError("授权成功但没有拿到有效凭据")
                uid = int(credential.musicid)
                nickname = f"QQ 用户 {uid}"
                try:
                    homepage = await api.user.get_homepage(
                        euin=credential.encrypt_uin, credential=credential
                    )
                    nickname = homepage.base_info.name or nickname
                    session.request_count += 1
                except Exception as exc:
                    handle.log(f"昵称读取失败，使用 QQ 号显示：{exc}", level="warn")
                payload = json.dumps(
                    credential.model_dump(by_alias=True), ensure_ascii=False
                )
                ctx.qq_store.save_account(uid, payload, nickname=nickname)
                ctx.qq_store.set_active_uid(uid)
                session.state = "confirmed"
                session.message = f"已登录：{nickname}"
                session.account = {
                    "uid": uid,
                    "nickname": nickname,
                    "vip": False,
                    "vip_type": 0,
                }
                handle.log(f"QQ 音乐登录成功：{nickname}")
                return {"ok": True, "account": session.account}
    raise RuntimeError("QQ 音乐登录流程异常结束")


__all__ = ["run_qq_login"]
