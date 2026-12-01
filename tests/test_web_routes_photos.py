"""iPod 照片目录管理路由测试。"""

from __future__ import annotations

import time

import pytest


@pytest.fixture
def ipod_ctx(web_store, ipod_root, tmp_path):
    from ipod_web.context import WebContext
    from ipod_web.jobs import JobManager

    return WebContext(
        store=web_store,
        jobs=JobManager(),
        ipod_path=str(ipod_root),
        cache_dir=tmp_path / "cache",
    )


@pytest.fixture
def ipod_client(ipod_ctx):
    from fastapi.testclient import TestClient

    from ipod_web.app import create_app

    with TestClient(create_app(ipod_ctx)) as client:
        yield client


def _wait_for_job(client, job_id: str) -> dict:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        detail = client.get(f"/api/jobs/{job_id}").json()
        if detail.get("state") in {"done", "failed", "cancelled"}:
            return detail
        time.sleep(0.02)
    raise AssertionError("照片作业未在超时前结束")


def test_no_device_returns_503(web_store, tmp_path) -> None:
    from fastapi.testclient import TestClient

    from ipod_web.app import create_app
    from ipod_web.context import WebContext
    from ipod_web.jobs import JobManager

    ctx = WebContext(
        store=web_store,
        jobs=JobManager(),
        ipod_path=str(tmp_path / "未连接的-iPod"),
        cache_dir=tmp_path / "cache",
    )
    with TestClient(create_app(ctx)) as client:
        response = client.get("/api/photos")

    assert response.status_code == 503


def test_import_preview_rejects_unsupported_file(ipod_client, tmp_path) -> None:
    source = tmp_path / "说明.txt"
    source.write_text("不是媒体文件")

    response = ipod_client.post(
        "/api/photos/import/preview",
        json={"kind": "photo", "paths": [str(source)]},
    )

    assert response.status_code == 400
    assert "不支持" in response.json()["detail"]


def test_delete_requires_preview_token(ipod_client) -> None:
    response = ipod_client.post(
        "/api/photos/delete",
        json={
            "kind": "photo",
            "ids": ["Photos/Imported/照片.jpg"],
            "preview_id": "",
        },
    )

    assert response.status_code == 409
    assert "重新预览" in response.json()["detail"]


def test_delete_preview_token_is_single_use(ipod_client, ipod_root) -> None:
    photo = ipod_root / "Photos" / "Imported" / "照片.jpg"
    photo.parent.mkdir(parents=True)
    photo.write_bytes(b"test image")
    item_id = "Photos/Imported/照片.jpg"

    preview = ipod_client.post(
        "/api/photos/delete/preview", json={"kind": "photo", "ids": [item_id]}
    )
    assert preview.status_code == 200
    token = preview.json()["preview_id"]

    response = ipod_client.post(
        "/api/photos/delete",
        json={"kind": "photo", "ids": [item_id], "preview_id": token},
    )
    assert response.status_code == 200
    detail = _wait_for_job(ipod_client, response.json()["job_id"])
    assert detail["state"] == "done"
    assert not photo.exists()

    repeated = ipod_client.post(
        "/api/photos/delete",
        json={"kind": "photo", "ids": [item_id], "preview_id": token},
    )
    assert repeated.status_code == 409


def test_delete_worker_rejects_path_outside_photos(ipod_ctx, ipod_root) -> None:
    from fastapi import HTTPException

    from ipod_web.routes.photos import _run_delete

    protected = ipod_root / "iPod_Control" / "iTunes" / "iTunesDB"
    assert protected.is_file()

    with pytest.raises(HTTPException, match="Photos"):
        _run_delete(ipod_ctx, None, ["iPod_Control/iTunes/iTunesDB"])

    assert protected.is_file()


def test_lists_photos_and_videos_separately(ipod_client, ipod_root) -> None:
    folder = ipod_root / "Photos" / "Imported"
    folder.mkdir(parents=True)
    (folder / "照片.jpg").write_bytes(b"photo")
    (folder / "视频.mp4").write_bytes(b"video")

    photos = ipod_client.get("/api/photos?kind=photo").json()
    videos = ipod_client.get("/api/photos?kind=video").json()

    assert [item["name"] for item in photos["items"]] == ["照片.jpg"]
    assert [item["name"] for item in videos["items"]] == ["视频.mp4"]
    assert photos["capabilities"]["photo"]["supported"] is True
    assert videos["capabilities"]["video"]["supported"] is True


def test_photo_preview_rejects_video_file(ipod_client, tmp_path) -> None:
    source = tmp_path / "错误类型.mp4"
    source.write_bytes(b"video")

    response = ipod_client.post(
        "/api/photos/import/preview",
        json={"kind": "photo", "paths": [str(source)]},
    )

    assert response.status_code == 400
    assert "照片文件" in response.json()["detail"]


def test_unknown_model_disables_media(ipod_ctx, ipod_client, monkeypatch) -> None:
    device = ipod_ctx.device()
    device.family = "无法识别的 iPod"
    device.generation = ""
    device.model_number = ""
    monkeypatch.setattr(ipod_ctx, "device", lambda: device)

    listed = ipod_client.get("/api/photos?kind=photo").json()
    response = ipod_client.post(
        "/api/photos/import/preview",
        json={"kind": "photo", "paths": ["/tmp/example.jpg"]},
    )

    assert listed["capabilities"]["photo"]["state"] == "unknown"
    assert response.status_code == 409
    assert "无法确认" in response.json()["detail"]


def test_delete_token_cannot_cross_media_kind(ipod_client, ipod_root) -> None:
    photo = ipod_root / "Photos" / "Imported" / "照片.jpg"
    photo.parent.mkdir(parents=True)
    photo.write_bytes(b"photo")
    item_id = "Photos/Imported/照片.jpg"
    token = ipod_client.post(
        "/api/photos/delete/preview",
        json={"kind": "photo", "ids": [item_id]},
    ).json()["preview_id"]

    response = ipod_client.post(
        "/api/photos/delete",
        json={"kind": "video", "ids": [item_id], "preview_id": token},
    )

    assert response.status_code == 409
    assert photo.exists()
