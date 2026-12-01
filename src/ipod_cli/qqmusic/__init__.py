"""QQ 音乐接入。

只使用 QQ 音乐公开返回、当前账号有权播放的完整 MP3；不请求试听片段，
也不请求或解密 MGG/MFLAC 等加密文件。
"""

from ipod_cli.qqmusic.client import QQ_LIKED_PLAYLIST_ID, QQMusicClient

__all__ = ["QQ_LIKED_PLAYLIST_ID", "QQMusicClient"]
