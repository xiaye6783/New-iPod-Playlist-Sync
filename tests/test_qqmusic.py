"""QQ 音乐适配层与平台隔离测试；所有 SDK 调用均为本地假对象。"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from types import SimpleNamespace

import pytest
from qqmusic_api import Credential
from qqmusic_api.modules.song import SongFileType

from ipod_cli.ncm.client import Playlist, Song
from ipod_cli.qqmusic.client import QQ_LIKED_PLAYLIST_ID, QQMusicClient
from ipod_cli.qqmusic.login import run_qq_login
from ipod_web.jobs import JobManager
from ipod_web.login import LoginSession


def credential_json(uid: int = 10001) -> str:
    return json.dumps(
        Credential(
            musicid=uid,
            musickey="valid-key",
            encryptUin="encrypted-uin",
        ).model_dump(by_alias=True)
    )


class _AsyncContextClient:
    instances: list[_AsyncContextClient] = []
    url_results: list[SimpleNamespace | list[SimpleNamespace]] = []

    def __init__(self, *args, **kwargs) -> None:
        self.requested_types: list[SongFileType] = []
        self.requested_files = []
        self.cdn_requests = 0
        self.song = SimpleNamespace(
            get_cdn_dispatch=self.get_cdn_dispatch,
            get_song_urls=self.get_song_urls,
        )
        type(self).instances.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    async def get_cdn_dispatch(self):
        self.cdn_requests += 1
        return SimpleNamespace(sip=["https://cdn.example/"])

    async def get_song_urls(self, files, *, file_type, credential):
        self.requested_types.append(file_type)
        self.requested_files.extend(files)
        result = type(self).url_results.pop(0)
        results = result if isinstance(result, list) else [result]
        return SimpleNamespace(data=results)


@pytest.fixture(autouse=True)
def _reset_fake_sdk() -> None:
    _AsyncContextClient.instances.clear()
    _AsyncContextClient.url_results.clear()


def _client_with_song() -> QQMusicClient:
    client = QQMusicClient(credential_json(), min_interval=0.2)
    client._song_files[7] = ("song-mid", "media-mid", 0)
    return client


def test_song_url_prefers_complete_320_mp3(monkeypatch) -> None:
    monkeypatch.setattr("ipod_cli.qqmusic.client.Client", _AsyncContextClient)
    monkeypatch.setattr("ipod_cli.qqmusic.client.asyncio.sleep", lambda _: _no_wait())
    _AsyncContextClient.url_results = [
        SimpleNamespace(mid="song-mid", result=0, purl="music/track.mp3", size=1234)
    ]

    result = _client_with_song().song_url(7, level="exhigh")

    assert result.available is True
    assert result.url == "https://cdn.example/music/track.mp3"
    assert result.bitrate == 320000
    assert _AsyncContextClient.instances[-1].requested_types == [SongFileType.MP3_320]


def test_song_url_falls_back_to_128_and_never_requests_encrypted(monkeypatch) -> None:
    monkeypatch.setattr("ipod_cli.qqmusic.client.Client", _AsyncContextClient)
    monkeypatch.setattr("ipod_cli.qqmusic.client.asyncio.sleep", lambda _: _no_wait())
    _AsyncContextClient.url_results = [
        SimpleNamespace(mid="song-mid", result=104003, purl="", size=0),
        SimpleNamespace(mid="song-mid", result=0, purl="music/standard.mp3", size=1000),
    ]

    result = _client_with_song().song_url(7, level="exhigh")

    assert result.available is True
    assert result.bitrate == 128000
    assert _AsyncContextClient.instances[-1].requested_types == [
        SongFileType.MP3_320,
        SongFileType.MP3_128,
    ]


def test_song_url_rejects_empty_or_denied_results(monkeypatch) -> None:
    monkeypatch.setattr("ipod_cli.qqmusic.client.Client", _AsyncContextClient)
    monkeypatch.setattr("ipod_cli.qqmusic.client.asyncio.sleep", lambda _: _no_wait())
    _AsyncContextClient.url_results = [
        SimpleNamespace(mid="song-mid", result=0, purl="", size=0),
        SimpleNamespace(mid="song-mid", result=104003, purl="music/partial.mp3", size=100),
    ]

    result = _client_with_song().song_url(7, level="exhigh")

    assert result.available is False
    assert result.url == ""
    assert result.unavailable_reason == "当前 QQ 音乐账号无完整歌曲权限（可能需要会员或购买）"
    assert _AsyncContextClient.instances[-1].cdn_requests == 0


def test_song_url_reports_permission_before_cdn_dispatch(monkeypatch) -> None:
    monkeypatch.setattr("ipod_cli.qqmusic.client.Client", _AsyncContextClient)
    monkeypatch.setattr("ipod_cli.qqmusic.client.asyncio.sleep", lambda _: _no_wait())
    _AsyncContextClient.url_results = [
        SimpleNamespace(mid="song-mid", result=104003, purl="", size=0),
        SimpleNamespace(mid="song-mid", result=104003, purl="", size=0),
    ]

    async def failing_cdn(self):
        raise RuntimeError("HTTPError: HTTP 504")

    monkeypatch.setattr(_AsyncContextClient, "get_cdn_dispatch", failing_cdn)
    result = _client_with_song().song_url(7, level="exhigh")

    assert result.available is False
    assert result.unavailable_reason == "当前 QQ 音乐账号无完整歌曲权限（可能需要会员或购买）"


def test_song_url_reports_vkey_failure_without_using_partial_url(monkeypatch) -> None:
    monkeypatch.setattr("ipod_cli.qqmusic.client.Client", _AsyncContextClient)
    monkeypatch.setattr("ipod_cli.qqmusic.client.asyncio.sleep", lambda _: _no_wait())
    _AsyncContextClient.url_results = [
        SimpleNamespace(mid="song-mid", result=104004, purl="", size=0),
        SimpleNamespace(mid="song-mid", result=104004, purl="music/partial.mp3", size=100),
    ]

    result = _client_with_song().song_url(7, level="exhigh")

    assert result.available is False
    assert result.url == ""
    assert result.unavailable_reason == "QQ 音乐未能生成完整歌曲链接"


def test_song_url_matches_mid_and_uses_fallback_cdn(monkeypatch) -> None:
    monkeypatch.setattr("ipod_cli.qqmusic.client.Client", _AsyncContextClient)
    monkeypatch.setattr("ipod_cli.qqmusic.client.asyncio.sleep", lambda _: _no_wait())
    _AsyncContextClient.url_results = [
        [
            SimpleNamespace(mid="other-mid", result=0, purl="music/wrong.mp3", size=1),
            SimpleNamespace(mid="song-mid", result=0, purl="/music/right.mp3", size=2),
        ]
    ]

    async def empty_cdn(self):
        return SimpleNamespace(sip=[])

    monkeypatch.setattr(_AsyncContextClient, "get_cdn_dispatch", empty_cdn)

    result = _client_with_song().song_url(7, level="standard")

    assert result.url == "https://isure.stream.qqmusic.qq.com/music/right.mp3"


def test_song_url_uses_fallback_cdn_when_dispatch_fails(monkeypatch) -> None:
    monkeypatch.setattr("ipod_cli.qqmusic.client.Client", _AsyncContextClient)
    monkeypatch.setattr("ipod_cli.qqmusic.client.asyncio.sleep", lambda _: _no_wait())
    _AsyncContextClient.url_results = [
        SimpleNamespace(mid="song-mid", result=0, purl="music/right.mp3", size=2)
    ]

    async def failing_cdn(self):
        raise RuntimeError("HTTPError: HTTP 504")

    monkeypatch.setattr(_AsyncContextClient, "get_cdn_dispatch", failing_cdn)
    result = _client_with_song().song_url(7, level="standard")

    assert result.available is True
    assert result.url == "https://isure.stream.qqmusic.qq.com/music/right.mp3"


def test_adapt_song_falls_back_to_song_mid_for_download_filename() -> None:
    client = QQMusicClient(credential_json())
    raw = SimpleNamespace(
        id=9,
        mid="song-mid",
        file=SimpleNamespace(media_mid=""),
        type=0,
        name="测试歌曲",
        singer=[],
        album=SimpleNamespace(name="测试专辑", id=88),
        interval=205,
        index_album=3,
        cover_url=lambda size: "",
    )

    client._adapt_song(raw)

    assert client._song_files[9] == ("song-mid", "song-mid", 0)


def test_cached_song_can_restore_playback_metadata() -> None:
    client = QQMusicClient(credential_json(), min_interval=0.2)
    song = Song(
        id=9,
        name="cached",
        source_mid="song-mid",
        source_media_mid="media-mid",
        source_type=7,
    )

    client.remember_song(song)

    assert client._song_files[9] == ("song-mid", "media-mid", 7)


async def _no_wait() -> None:
    return None


def test_adapt_song_preserves_metadata_and_order() -> None:
    client = QQMusicClient(credential_json())
    raw = SimpleNamespace(
        id=9,
        mid="song-mid",
        file=SimpleNamespace(media_mid="media-mid"),
        type=0,
        name="测试歌曲",
        singer=[SimpleNamespace(name="歌手甲"), SimpleNamespace(name="歌手乙")],
        album=SimpleNamespace(name="测试专辑", id=88),
        interval=205,
        index_album=3,
        cover_url=lambda size: f"https://cover.example/{size}",
    )

    song = client._adapt_song(raw)

    assert song.id == 9
    assert song.artists == ["歌手甲", "歌手乙"]
    assert song.duration_ms == 205000
    assert song.track_no == 3
    assert client._song_files[9] == ("song-mid", "media-mid", 0)


class _PlaylistClient:
    def __init__(self, *args, **kwargs) -> None:
        self.user = SimpleNamespace(
            get_created_songlist=self.get_created_songlist,
            get_fav_songlist=self.get_fav_songlist,
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    async def get_created_songlist(self, *, uin, credential):
        return SimpleNamespace(
            playlists=[
                SimpleNamespace(
                    id=100,
                    dirid=201,
                    title="我喜欢",
                    songnum=12,
                    nick="测试账号",
                ),
                SimpleNamespace(
                    id=101,
                    dirid=202,
                    title="通勤",
                    songnum=8,
                    nick="测试账号",
                ),
                SimpleNamespace(
                    id=102,
                    dirid=203,
                    title="我喜欢",
                    songnum=3,
                    nick="测试账号",
                ),
            ]
        )

    async def get_fav_songlist(self, **kwargs):
        return SimpleNamespace(playlists=[], hasmore=0)


def test_user_playlists_maps_native_liked_playlist_without_duplicate(
    monkeypatch,
) -> None:
    monkeypatch.setattr("ipod_cli.qqmusic.client.Client", _PlaylistClient)
    monkeypatch.setattr("ipod_cli.qqmusic.client.asyncio.sleep", lambda _: _no_wait())

    playlists = QQMusicClient(credential_json(), min_interval=0.2).user_playlists(10001)

    assert [item.id for item in playlists] == [QQ_LIKED_PLAYLIST_ID, 101, 102]
    assert playlists[0].name == "我喜欢"
    assert playlists[0].is_liked is True
    assert playlists[2].is_liked is False


class _FakeQQClient:
    def __init__(self) -> None:
        self.request_count = 0
        self.threads: list[str] = []

    def user_playlists(self, uid: int, cookie: str = "") -> list[Playlist]:
        self.request_count += 1
        self.threads.append(threading.current_thread().name)
        return [
            Playlist(
                id=QQ_LIKED_PLAYLIST_ID,
                name="我喜欢的音乐",
                track_count=2,
                special_type=5,
            ),
            Playlist(id=300, name="QQ 自建歌单", track_count=2),
        ]

    def playlist_tracks(
        self, playlist_id: int, expected: int = 0, cookie: str = ""
    ) -> list[Song]:
        self.request_count += 1
        self.threads.append(threading.current_thread().name)
        return [
            Song(id=2, name="第二首", artists=["歌手乙"]),
            Song(id=1, name="第一首", artists=["歌手甲"]),
        ]

    def liked_playlist_id(self, uid: int = 0, cookie: str = "") -> int:
        return QQ_LIKED_PLAYLIST_ID

    def liked_song_ids(self, uid: int = 0, cookie: str = "") -> list[int]:
        return [2, 1]

    def song_details(self, song_ids: list[int], cookie: str = "") -> list[Song]:
        return self.playlist_tracks(QQ_LIKED_PLAYLIST_ID)


def _seed_platform_accounts(web_ctx) -> None:
    web_ctx.store.save_account(1, "netease-cookie", nickname="网易云账号")
    web_ctx.store.set_active_uid(1)
    web_ctx.qq_store.save_account(2, credential_json(2), nickname="QQ 账号")
    web_ctx.qq_store.set_active_uid(2)


def test_qq_routes_use_separate_account_store_and_shared_job_queue(
    web_ctx, web_client, monkeypatch
) -> None:
    _seed_platform_accounts(web_ctx)
    fake = _FakeQQClient()
    monkeypatch.setattr(web_ctx, "qq_client", lambda: fake)

    playlists = web_client.get("/api/qqmusic/playlists").json()
    songs = web_client.get(
        f"/api/qqmusic/playlists/{QQ_LIKED_PLAYLIST_ID}/songs"
    ).json()

    assert [item["id"] for item in playlists["playlists"]] == [-1, 300]
    assert [item["id"] for item in songs["songs"]] == [2, 1]
    assert fake.threads
    assert all(name.startswith("ipod-job") for name in fake.threads)
    assert web_ctx.store.active_account().nickname == "网易云账号"
    assert web_ctx.qq_store.active_account().nickname == "QQ 账号"
    assert web_ctx.qq_context().jobs is web_ctx.jobs


def test_switching_and_removing_qq_account_does_not_touch_netease(
    web_ctx, web_client
) -> None:
    _seed_platform_accounts(web_ctx)
    web_ctx.qq_store.save_account(3, credential_json(3), nickname="QQ 备用账号")

    switched = web_client.post("/api/qqmusic/account/use", json={"uid": 3})
    removed = web_client.post("/api/qqmusic/account/remove", json={"uid": 2})

    assert switched.status_code == 200
    assert removed.status_code == 200
    assert web_ctx.qq_store.active_account().uid == 3
    assert web_ctx.store.active_account().uid == 1
    assert web_ctx.store.get_account(1).cookie == "netease-cookie"


def test_qq_cache_clear_does_not_delete_netease_cache(web_ctx, web_client) -> None:
    netease_file = web_ctx.cache_dir / "1.mp3"
    qq_file = web_ctx.qq_cache_dir / "2.mp3"
    netease_file.parent.mkdir(parents=True)
    qq_file.parent.mkdir(parents=True)
    netease_file.write_bytes(b"netease")
    qq_file.write_bytes(b"qqmusic")
    web_ctx.store.remember_download(1, netease_file, size=8)
    web_ctx.qq_store.remember_download(2, qq_file, size=7)

    response = web_client.post("/api/qqmusic/cache/clear")

    assert response.status_code == 200
    assert netease_file.exists()
    assert web_ctx.store.cached_download(1) is not None
    assert not qq_file.exists()
    assert web_ctx.qq_store.cached_download(2) is None


def test_qq_login_cancel_interrupts_event_wait_immediately(monkeypatch) -> None:
    entered = threading.Event()

    class BlockingSession:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def get_qrcode(self):
            return SimpleNamespace(data=b"png")

        async def iter_events(self):
            entered.set()
            await asyncio.sleep(60)
            if False:
                yield None

    class LoginClient(_AsyncContextClient):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            self.login = object()

    monkeypatch.setattr("ipod_cli.qqmusic.login.Client", LoginClient)
    monkeypatch.setattr("ipod_cli.qqmusic.login.QRCodeLoginSession", BlockingSession)

    jobs = JobManager()
    session = LoginSession()
    ctx = SimpleNamespace()
    job = jobs.submit(
        "qqmusic_login",
        "QQ 音乐扫码登录",
        lambda handle: run_qq_login(ctx, handle, session),
    )
    assert entered.wait(2)

    started = time.monotonic()
    assert jobs.cancel(job.id) is True
    assert jobs.wait_idle(2)

    assert time.monotonic() - started < 1
    assert session.state == "cancelled"
    assert jobs.get(job.id).state == "cancelled"
