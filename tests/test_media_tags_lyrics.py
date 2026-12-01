from __future__ import annotations

from pathlib import Path

from mutagen.id3 import ID3

from ipod_cli.media_tags import read_embedded_lyrics, write_media_tags


def _make_mp3(path: Path) -> None:
    # A valid empty MP3 frame is enough for Mutagen to create an ID3 tag.
    path.write_bytes(b"\xff\xfb\x90\x64" + b"\x00" * 417)


def test_mp3_uses_itunes_compatible_id3v23_utf16_uslt(tmp_path: Path) -> None:
    path = tmp_path / "song.mp3"
    _make_mp3(path)
    source = "\ufeff中文\x00歌词\n日本語"

    write_media_tags(
        path,
        title="标题",
        artist="艺人",
        album="专辑",
        lyrics=source,
    )

    tags = ID3(str(path))
    assert tags.version[:2] == (2, 3)
    uslt = tags.getall("USLT")
    assert len(uslt) == 1
    assert uslt[0].lang == "eng"
    assert uslt[0].encoding == 1
    assert uslt[0].text == "中文歌词\n日本語"
    assert read_embedded_lyrics(path) == "中文歌词\n日本語"
