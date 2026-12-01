"""音乐平台状态的回归测试。"""

from __future__ import annotations


def test_platform_status_reports_supported_platforms(web_client, web_store, web_ctx) -> None:
    web_store.save_account(1, "netease-cookie", nickname="网易云账号")
    web_ctx.qq_store.save_account(2, "qq-cookie", nickname="QQ 账号")

    data = web_client.get("/api/platforms/status").json()["platforms"]

    assert data == {
        "netease": {"logged_in": True, "nickname": "网易云账号", "vip": False},
        "qqmusic": {"logged_in": True, "nickname": "QQ 账号", "vip": False},
    }
    assert web_store.active_account().uid == 1
    assert web_ctx.qq_store.active_account().uid == 2


def test_removed_kugou_routes_are_unavailable(web_client) -> None:
    response = web_client.get("/api/kugou/account/list")
    assert response.status_code == 404
