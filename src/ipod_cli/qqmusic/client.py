"""QQ 音乐 API 到现有下载/同步引擎的同步适配器。"""

from __future__ import annotations

import asyncio
import json
import time
import urllib.request
from collections.abc import Coroutine
from dataclasses import dataclass
from typing import Any, TypeVar

from qqmusic_api import Client, Credential
from qqmusic_api.modules.song import SongFileInfo, SongFileType

from ipod_cli.ncm.client import Playlist, Song, SongUrl
from ipod_cli.ncm.netutil import read_with_deadline

QQ_LIKED_PLAYLIST_ID = -1
_QQ_LIKED_DIR_ID = 201
_QQ_CDN_FALLBACK = "https://isure.stream.qqmusic.qq.com/"
_QQ_URL_ERROR_MESSAGES = {
    104003: "当前 QQ 音乐账号无完整歌曲权限（可能需要会员或购买）",
    104004: "QQ 音乐未能生成完整歌曲链接",
    104013: "QQ 音乐限制当前设备播放此歌曲",
}
_PAGE_SIZE = 100
_T = TypeVar("_T")


class QQMusicError(RuntimeError):
    """QQ 音乐请求失败或返回的数据不满足完整歌曲要求。"""


@dataclass(frozen=True)
class QQAccount:
    uid: int
    nickname: str
    credential_json: str
    vip_type: int = 0


class QQMusicClient:
    """同步客户端；每个顶层调用使用自己的事件循环和 API 客户端。"""

    def __init__(
        self,
        credential_json: str = "",
        *,
        timeout: int = 30,
        min_interval: float = 0.35,
    ) -> None:
        self.credential_json = credential_json
        self.timeout = timeout
        self.min_interval = max(min_interval, 0.2)
        self.request_count = 0
        self._song_files: dict[int, tuple[str, str, int]] = {}
        self._last_request_at: float | None = None

    def _credential(self) -> Credential:
        if not self.credential_json:
            raise QQMusicError("还没有登录 QQ 音乐账号，请先到“账号”菜单扫码登录")
        try:
            credential = Credential.model_validate(json.loads(self.credential_json))
        except (ValueError, TypeError) as exc:
            raise QQMusicError("QQ 音乐登录信息已损坏，请移除账号后重新登录") from exc
        if not credential.is_valid():
            raise QQMusicError("QQ 音乐登录已失效，请重新扫码登录")
        return credential

    def _run(self, operation: Coroutine[Any, Any, _T]) -> _T:
        return asyncio.run(operation)

    async def _call(self, awaitable):
        if self._last_request_at is not None:
            wait = self.min_interval - (time.monotonic() - self._last_request_at)
            if wait > 0:
                await asyncio.sleep(wait)
        try:
            return await awaitable
        finally:
            self._last_request_at = time.monotonic()
            self.request_count += 1

    def user_playlists(self, uid: int, cookie: str = "") -> list[Playlist]:
        return self._run(self._user_playlists())

    async def _user_playlists(self) -> list[Playlist]:
        credential = self._credential()
        async with Client(credential=credential, max_concurrency=1) as api:
            created = await self._call(
                api.user.get_created_songlist(
                    uin=credential.musicid, credential=credential
                )
            )
            result: list[Playlist] = []
            seen: set[int] = set()
            liked_found = False
            for index, item in enumerate(created.playlists):
                if item.id in seen:
                    continue
                seen.add(item.id)
                is_liked = not liked_found and (
                    item.dirid == _QQ_LIKED_DIR_ID
                    or (
                        index == 0
                        and item.title.strip()
                        in {"我喜欢", "我喜欢的音乐", "我喜欢的歌曲"}
                    )
                )
                if is_liked:
                    liked_found = True
                result.append(
                    Playlist(
                        id=QQ_LIKED_PLAYLIST_ID if is_liked else item.id,
                        name=item.title,
                        track_count=item.songnum,
                        creator=item.nick,
                        special_type=5 if is_liked else 0,
                    )
                )

            page = 1
            while True:
                fav = await self._call(
                    api.user.get_fav_songlist(
                        euin=credential.encrypt_uin,
                        page=page,
                        num=50,
                        credential=credential,
                    )
                )
                for item in fav.playlists:
                    if item.id in seen:
                        continue
                    seen.add(item.id)
                    result.append(
                        Playlist(
                            id=item.id,
                            name=item.title,
                            track_count=item.songnum,
                            creator=item.nickname,
                            subscribed=True,
                        )
                    )
                if not fav.hasmore or not fav.playlists:
                    break
                page += 1
            return result

    def playlist_tracks(
        self, playlist_id: int, expected: int = 0, cookie: str = ""
    ) -> list[Song]:
        return self._run(self._playlist_tracks(playlist_id))

    def liked_playlist_id(self, uid: int = 0, cookie: str = "") -> int:
        """让通用同步引擎把 QQ 的“我喜欢”当作虚拟歌单读取。"""
        return QQ_LIKED_PLAYLIST_ID

    def liked_song_ids(self, uid: int = 0, cookie: str = "") -> list[int]:
        return [song.id for song in self.playlist_tracks(QQ_LIKED_PLAYLIST_ID)]

    def song_details(self, song_ids: list[int], cookie: str = "") -> list[Song]:
        wanted = set(song_ids)
        return [
            song
            for song in self.playlist_tracks(QQ_LIKED_PLAYLIST_ID)
            if song.id in wanted
        ]

    async def _playlist_tracks(self, playlist_id: int) -> list[Song]:
        credential = self._credential()
        songs: list[Song] = []
        async with Client(credential=credential, max_concurrency=1) as api:
            page = 1
            while True:
                if playlist_id == QQ_LIKED_PLAYLIST_ID:
                    response = await self._call(
                        api.user.get_fav_song(
                            euin=credential.encrypt_uin,
                            page=page,
                            num=_PAGE_SIZE,
                            credential=credential,
                        )
                    )
                else:
                    response = await self._call(
                        api.songlist.get_detail(
                            songlist_id=playlist_id,
                            page=page,
                            num=_PAGE_SIZE,
                        )
                    )
                songs.extend(self._adapt_song(raw) for raw in response.songs)
                if not response.hasmore or not response.songs:
                    break
                page += 1
        return songs

    def _adapt_song(self, raw: Any) -> Song:
        media_mid = raw.file.media_mid or raw.mid
        self._song_files[raw.id] = (raw.mid, media_mid, raw.type)
        return Song(
            id=raw.id,
            name=raw.name,
            artists=[s.name for s in raw.singer if s.name],
            album=raw.album.name,
            album_id=raw.album.id,
            cover_url=raw.cover_url(500),
            duration_ms=raw.interval * 1000,
            track_no=raw.index_album,
            source_mid=raw.mid,
            source_media_mid=media_mid,
            source_type=raw.type,
        )

    def remember_song(self, song: Song) -> None:
        """Restore QQ VKey metadata carried by a cached playlist song."""
        if not song.source_mid:
            return
        self._song_files[song.id] = (
            song.source_mid,
            song.source_media_mid or song.source_mid,
            song.source_type,
        )

    def song_url(self, song_id: int, level: str = "exhigh", cookie: str = "") -> SongUrl:
        details = self._song_files.get(song_id)
        if details is None:
            raise QQMusicError("歌曲元数据已过期，请刷新歌单后重试")
        return self._run(self._song_url(song_id, details, level))

    async def _song_url(
        self, song_id: int, details: tuple[str, str, int], level: str
    ) -> SongUrl:
        credential = self._credential()
        choices = (
            [SongFileType.MP3_128]
            if level == "standard"
            else [SongFileType.MP3_320, SongFileType.MP3_128]
        )
        mid, media_mid, song_type = details
        failure_codes: list[int] = []
        async with Client(credential=credential, max_concurrency=1) as api:
            for file_type in choices:
                response = await self._call(
                    api.song.get_song_urls(
                        [
                            SongFileInfo(
                                mid=mid,
                                file_type=file_type,
                                media_mid=media_mid,
                                song_type=song_type,
                            )
                        ],
                        file_type=file_type,
                        credential=credential,
                    )
                )
                item = next(
                    (candidate for candidate in response.data if candidate.mid == mid),
                    response.data[0] if response.data else None,
                )
                if item is not None and item.result == 0 and item.purl:
                    base_url = _QQ_CDN_FALLBACK
                    try:
                        cdn = await self._call(api.song.get_cdn_dispatch())
                        if cdn.sip:
                            base_url = cdn.sip[0]
                    except Exception:
                        # VKey 已确认当前账号有完整歌曲权限。CDN 调度只是选域名，
                        # 它超时不该盖掉权限结果，官方流媒体域名仍可直接使用。
                        pass
                    return SongUrl(
                        song_id=song_id,
                        url=f"{base_url.rstrip('/')}/{item.purl.lstrip('/')}",
                        level="exhigh" if file_type == SongFileType.MP3_320 else "standard",
                        bitrate=320000 if file_type == SongFileType.MP3_320 else 128000,
                        size=int(getattr(item, "size", 0) or 0),
                        trial=False,
                    )
                if item is not None:
                    failure_codes.append(item.result)
        reason = next(
            (
                _QQ_URL_ERROR_MESSAGES[code]
                for code in failure_codes
                if code in _QQ_URL_ERROR_MESSAGES
            ),
            "QQ 音乐没有返回可用的完整 MP3 链接",
        )
        return SongUrl(song_id=song_id, unavailable_reason=reason)

    def cover_bytes(self, cover_url: str, size: int = 600) -> bytes:
        if not cover_url:
            return b""
        request = urllib.request.Request(
            cover_url, headers={"User-Agent": "iPod-Playlist-Sync/0.5"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return read_with_deadline(response, seconds=60.0, max_bytes=10 * 1024 * 1024)
        except Exception:
            return b""


__all__ = ["QQAccount", "QQMusicClient", "QQMusicError", "QQ_LIKED_PLAYLIST_ID"]
