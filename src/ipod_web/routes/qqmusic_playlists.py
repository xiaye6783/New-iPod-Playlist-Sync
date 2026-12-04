"""QQ 音乐歌单路由；复用经过验证的规划、下载和 iPod 同步实现。"""

from fastapi import APIRouter, Depends, Query

from ipod_web.context import WebContext
from ipod_web.deps import get_ctx
from ipod_web.routes import playlists, settings

router = APIRouter(prefix="/api/qqmusic", tags=["QQ 音乐歌单"])


def _ctx(ctx: WebContext):
    return ctx.qq_context()


@router.get("/playlists")
def list_playlists(refresh: bool = False, ctx: WebContext = Depends(get_ctx)):
    return playlists.list_playlists(refresh=refresh, ctx=_ctx(ctx))


@router.get("/playlists/{playlist_id}/songs")
def playlist_songs(
    playlist_id: int, page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
    status: str = "all", search: str = "", ctx: WebContext = Depends(get_ctx),
):
    return playlists.playlist_songs(playlist_id, page, size, status, search, _ctx(ctx))


@router.get("/playlists/{playlist_id}/songs/{song_id}/play-url")
def playlist_play_url(
    playlist_id: int, song_id: int, ctx: WebContext = Depends(get_ctx)
):
    return playlists.play_url_result(_ctx(ctx), playlist_id, song_id)


@router.get("/playlists/{playlist_id}/ids")
def playlist_ids(playlist_id: int, status: str = "all", ctx: WebContext = Depends(get_ctx)):
    return playlists.playlist_ids(playlist_id, status, _ctx(ctx))


@router.post("/playlists/{playlist_id}/plan")
def plan(playlist_id: int, payload: playlists.DownloadRequest, ctx: WebContext = Depends(get_ctx)):
    return playlists.plan_only(playlist_id, payload, _ctx(ctx))


@router.post("/playlists/{playlist_id}/download")
def download(playlist_id: int, payload: playlists.DownloadRequest, ctx: WebContext = Depends(get_ctx)):
    return playlists.download_playlist(playlist_id, payload, _ctx(ctx))


@router.post("/cache/remove")
def remove_cache(payload: settings.RemoveLocalRequest, ctx: WebContext = Depends(get_ctx)):
    return settings.remove_cache_entries(payload, _ctx(ctx))


@router.get("/cache")
def read_cache(ctx: WebContext = Depends(get_ctx)):
    return settings.read_cache(_ctx(ctx))


@router.post("/cache/clear")
def clear_cache(ctx: WebContext = Depends(get_ctx)):
    return settings.clear_cache(_ctx(ctx))
