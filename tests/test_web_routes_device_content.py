"""经典 iPod 个人信息文件管理路由测试。"""

from __future__ import annotations

import pytest


@pytest.fixture
def content_ctx(web_store, ipod_root, tmp_path):
    from ipod_web.context import WebContext
    from ipod_web.jobs import JobManager

    return WebContext(
        store=web_store,
        jobs=JobManager(),
        ipod_path=str(ipod_root),
        cache_dir=tmp_path / "cache",
    )


@pytest.fixture
def content_client(content_ctx):
    from fastapi.testclient import TestClient

    from ipod_web.app import create_app

    with TestClient(create_app(content_ctx)) as client:
        yield client


def test_note_is_created_under_notes(content_client, content_ctx, ipod_root) -> None:
    response = content_client.post(
        "/api/device-content/notes",
        json={"title": "旅行清单", "content": "充电线\n耳机"},
    )

    assert response.status_code == 200
    assert content_ctx.jobs.wait_idle(5)
    note = ipod_root / "Notes" / "旅行清单.txt"
    assert note.read_bytes() == "\ufeff充电线\n耳机".encode("utf-8")


def test_saved_note_can_be_read_and_edited_with_unicode(
    content_client, content_ctx, ipod_root
) -> None:
    created = content_client.post(
        "/api/device-content/notes",
        json={"title": "多语言", "content": "中文 日本語 한국어"},
    )
    assert created.status_code == 200
    assert content_ctx.jobs.wait_idle(5)
    item_id = "Notes/多语言.txt"
    read = content_client.get(
        "/api/device-content/item",
        params={"kind": "notes", "item_id": item_id},
    )
    assert read.status_code == 200
    assert read.json()["content"] == "中文 日本語 한국어"
    edited = content_client.post(
        "/api/device-content/edit",
        json={"kind": "notes", "item_id": item_id, "content": "修改後 日本語 한국어"},
    )
    assert edited.status_code == 200
    assert content_ctx.jobs.wait_idle(5)
    assert (ipod_root / item_id).read_bytes() == "\ufeff修改後 日本語 한국어".encode("utf-8")


def test_saved_note_can_be_renamed_and_rejects_existing_name(
    content_client, content_ctx, ipod_root
) -> None:
    created = content_client.post(
        "/api/device-content/notes",
        json={"title": "旧文件名", "content": "内容"},
    )
    assert created.status_code == 200
    assert content_ctx.jobs.wait_idle(5)

    edited = content_client.post(
        "/api/device-content/edit",
        json={
            "kind": "notes",
            "item_id": "Notes/旧文件名.txt",
            "name": "新文件名.txt",
            "content": "更新后的内容",
        },
    )
    assert edited.status_code == 200
    assert content_ctx.jobs.wait_idle(5)
    assert not (ipod_root / "Notes/旧文件名.txt").exists()
    assert (ipod_root / "Notes/新文件名.txt").read_text(encoding="utf-8-sig") == "更新后的内容"

    second = content_client.post(
        "/api/device-content/notes",
        json={"title": "另一个文件", "content": "另一份内容"},
    )
    assert second.status_code == 200
    assert content_ctx.jobs.wait_idle(5)

    duplicate = content_client.post(
        "/api/device-content/edit",
        json={
            "kind": "notes",
            "item_id": "Notes/另一个文件.txt",
            "name": "新文件名.txt",
            "content": "再次编辑",
        },
    )
    assert duplicate.status_code == 409


def test_unknown_model_disables_writes(
    content_client, content_ctx, monkeypatch, tmp_path
) -> None:
    device = content_ctx.device()
    device.family = "无法识别的 iPod"
    device.generation = ""
    device.model_number = ""
    monkeypatch.setattr(content_ctx, "device", lambda: device)
    contact = tmp_path / "联系人.vcf"
    contact.write_text("BEGIN:VCARD\nEND:VCARD\n")

    listed = content_client.get("/api/device-content").json()
    response = content_client.post(
        "/api/device-content/import",
        json={"kind": "contacts", "paths": [str(contact)]},
    )

    assert listed["supported"] is False
    assert response.status_code == 409
    assert "无法确认" in response.json()["detail"]


def test_import_is_validated_before_job_is_queued(content_client, content_ctx) -> None:
    before = content_ctx.jobs.queued_count
    response = content_client.post(
        "/api/device-content/import",
        json={"kind": "contacts", "paths": ["/不存在/联系人.vcf"]},
    )

    assert response.status_code == 400
    assert content_ctx.jobs.queued_count == before


def test_delete_cannot_escape_content_folder(content_client, ipod_root) -> None:
    protected = ipod_root / "iPod_Control" / "iTunes" / "iTunesDB"
    assert protected.is_file()

    response = content_client.post(
        "/api/device-content/delete/preview",
        json={
            "kind": "notes",
            "ids": ["iPod_Control/iTunes/iTunesDB"],
        },
    )

    assert response.status_code == 400
    assert protected.is_file()
