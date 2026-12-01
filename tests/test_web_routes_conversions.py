"""本地格式转换产物管理路由测试。"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def conversion_ctx(web_store, tmp_path):
    from ipod_web.context import WebContext
    from ipod_web.jobs import JobManager

    return WebContext(
        store=web_store,
        jobs=JobManager(),
        cache_dir=tmp_path / "cache",
    )


@pytest.fixture
def conversion_client(conversion_ctx):
    from fastapi.testclient import TestClient

    from ipod_web.app import create_app

    with TestClient(create_app(conversion_ctx)) as client:
        yield client


@pytest.mark.parametrize("suffix", ["ncm", "mgg", "mflac", "kgg", "kgm", "kgma"])
def test_encrypted_formats_are_accepted_for_queued_decoding(
    conversion_client, tmp_path, monkeypatch, suffix
) -> None:
    source = tmp_path / f"受保护音频.{suffix}"
    source.write_bytes(b"encrypted")
    monkeypatch.setattr("ipod_web.routes.conversions.require_ffmpeg", lambda: "/usr/bin/ffmpeg")

    response = conversion_client.post(
        "/api/conversions/preview",
        json={"paths": [str(source)], "target": "mp3"},
    )

    assert response.status_code == 200
    assert response.json()["items"] == [
        {"name": source.name, "format": suffix.upper()}
    ]


def test_ncm_is_accepted_as_a_convertible_source(conversion_client, tmp_path, monkeypatch) -> None:
    source = tmp_path / "网易云歌曲.ncm"
    source.write_bytes(b"ncm audio container")
    monkeypatch.setattr("ipod_web.routes.conversions.require_ffmpeg", lambda: "/usr/bin/ffmpeg")

    response = conversion_client.post(
        "/api/conversions/preview",
        json={"paths": [str(source)], "target": "wav"},
    )

    assert response.status_code == 200
    assert response.json()["items"] == [{"name": source.name, "format": "NCM"}]


def test_encrypted_source_is_decoded_before_ffmpeg_and_temp_is_cleaned(
    conversion_client, conversion_ctx, tmp_path, monkeypatch
) -> None:
    from ipod_web.routes import conversions

    source = tmp_path / "网易云歌曲.ncm"
    original = b"encrypted ncm"
    source.write_bytes(original)
    seen_inputs: list[str] = []

    monkeypatch.setattr(conversions, "require_ffmpeg", lambda: "/usr/bin/ffmpeg")
    monkeypatch.setattr(
        conversions,
        "decrypt_bytes",
        lambda data, extension: SimpleNamespace(
            data=b"ID3\x04\x00\x00decoded audio", ext=".mp3"
        ),
    )

    def fake_run(command, **_kwargs):
        input_path = command[command.index("-i") + 1]
        seen_inputs.append(input_path)
        assert input_path != str(source)
        assert Path(input_path).read_bytes().startswith(b"ID3")
        Path(command[-1]).write_bytes(b"converted")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(conversions.subprocess, "run", fake_run)
    response = conversion_client.post(
        "/api/conversions",
        json={"paths": [str(source)], "target": "mp3"},
    )

    assert response.status_code == 200
    assert conversion_ctx.jobs.wait_idle(5)
    job = conversion_ctx.jobs.get(response.json()["job_id"])
    assert job is not None and job.state == "done"
    assert job.items[0]["status"] == "done"
    assert source.read_bytes() == original
    assert seen_inputs and not Path(seen_inputs[0]).exists()


def test_missing_encrypted_key_has_clear_item_error(
    conversion_client, conversion_ctx, tmp_path, monkeypatch
) -> None:
    from ipod_cli.media_unlock.formats import DecryptError
    from ipod_web.routes import conversions

    source = tmp_path / "无本地密钥.mgg"
    source.write_bytes(b"encrypted")
    monkeypatch.setattr(conversions, "require_ffmpeg", lambda: "/usr/bin/ffmpeg")

    def fail_decode(*_args):
        raise DecryptError("格式未识别")

    monkeypatch.setattr(conversions, "decrypt_bytes", fail_decode)
    response = conversion_client.post(
        "/api/conversions",
        json={"paths": [str(source)], "target": "wav"},
    )

    assert response.status_code == 200
    assert conversion_ctx.jobs.wait_idle(5)
    job = conversion_ctx.jobs.get(response.json()["job_id"])
    assert job is not None and job.state == "failed"
    assert job.items[0]["status"] == "failed"
    assert "本地密钥" in job.items[0]["reason"]
    assert "ffmpeg" not in job.items[0]["reason"].lower()


def test_conversion_list_describes_supported_formats(conversion_client, monkeypatch) -> None:
    monkeypatch.setattr("ipod_web.routes.conversions.require_ffmpeg", lambda: "/usr/bin/ffmpeg")

    response = conversion_client.get("/api/conversions")

    assert response.status_code == 200
    assert "NCM" in response.json()["supported_formats"]
    assert response.json()["encrypted_formats"][0] == "NCM"


def test_delete_requires_preview_and_token_is_single_use(
    conversion_client, conversion_ctx
) -> None:
    from ipod_web.routes.conversions import _root

    output = _root(conversion_ctx) / "已转换.mp3"
    output.parent.mkdir(parents=True)
    output.write_bytes(b"audio")

    missing = conversion_client.post(
        "/api/conversions/delete",
        json={"ids": [output.name], "preview_id": ""},
    )
    assert missing.status_code == 409

    preview = conversion_client.post(
        "/api/conversions/delete/preview", json={"ids": [output.name]}
    )
    token = preview.json()["preview_id"]
    deleted = conversion_client.post(
        "/api/conversions/delete",
        json={"ids": [output.name], "preview_id": token},
    )
    assert deleted.status_code == 200
    assert conversion_ctx.jobs.wait_idle(5)
    assert not output.exists()

    repeated = conversion_client.post(
        "/api/conversions/delete",
        json={"ids": [output.name], "preview_id": token},
    )
    assert repeated.status_code == 409


def test_paths_cannot_escape_converted_directory(
    conversion_client, conversion_ctx, tmp_path
) -> None:
    protected = tmp_path / "protected.mp3"
    protected.write_bytes(b"keep")

    response = conversion_client.post(
        "/api/conversions/delete/preview", json={"ids": ["../protected.mp3"]}
    )

    assert response.status_code == 400
    assert protected.read_bytes() == b"keep"


def test_sync_queues_existing_converted_files(
    conversion_client, conversion_ctx, monkeypatch
) -> None:
    from ipod_web.routes import conversions

    output = conversions._root(conversion_ctx) / "同步.mp3"
    output.parent.mkdir(parents=True)
    output.write_bytes(b"audio")
    received: list[str] = []

    def fake_import(ctx, handle, paths):
        received.extend(paths)
        return {"imported": len(paths)}

    monkeypatch.setattr(conversions, "_run_import", fake_import)
    response = conversion_client.post(
        "/api/conversions/sync", json={"ids": [output.name]}
    )

    assert response.status_code == 200
    assert conversion_ctx.jobs.wait_idle(5)
    assert received == [str(output)]

