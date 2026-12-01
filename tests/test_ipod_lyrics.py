from __future__ import annotations

import struct

from iopenpod.itunesdb_writer import TrackInfo
from iopenpod.itunesdb_writer.mhit_writer import write_mhit
from ipod_cli.lyrics import lyrics_for_ipod


def _lyrics_mhod(chunk: bytes) -> tuple[int, str] | None:
    """Find the type-10 MHOD and return its byte length and decoded text."""
    header_size = struct.unpack_from("<I", chunk, 4)[0]
    child_count = struct.unpack_from("<I", chunk, 12)[0]
    offset = header_size
    for _ in range(child_count):
        assert chunk[offset : offset + 4] == b"mhod"
        total = struct.unpack_from("<I", chunk, offset + 8)[0]
        mhod_type = struct.unpack_from("<I", chunk, offset + 12)[0]
        if mhod_type == 10:
            string_length = struct.unpack_from("<I", chunk, offset + 28)[0]
            raw = chunk[offset + 40 : offset + 40 + string_length]
            return string_length, raw.decode("utf-16-le")
        offset += total
    return None


def test_lrc_is_cleaned_only_for_ipod_database() -> None:
    source = "[ar:测试]\n[00:01.20]第一句\n[00:02]第二句\n[00:03.00]日本語"
    assert lyrics_for_ipod(source) == "第一句\n第二句\n日本語"

    track = TrackInfo(
        title="测试",
        location=":iPod_Control:Music:F00:TEST.mp3",
        filetype="mp3",
        lyrics=source,
        has_lyrics=True,
    )
    result = _lyrics_mhod(write_mhit(track, 1))
    assert result == (len("第一句\n第二句\n日本語".encode("utf-16-le")), "第一句\n第二句\n日本語")


def test_empty_lrc_does_not_set_lyrics_flag_or_mhod() -> None:
    track = TrackInfo(
        title="仅有头信息",
        location=":iPod_Control:Music:F00:TEST.mp3",
        filetype="mp3",
        lyrics="[ar:艺人]\n[al:专辑]",
        has_lyrics=True,
    )
    chunk = write_mhit(track, 1)
    assert chunk[0xB0] == 0
    assert _lyrics_mhod(chunk) is None


def test_plain_unicode_lyrics_are_preserved() -> None:
    text = "中文歌词\nEnglish lyrics\n한국어\n日本語"
    assert lyrics_for_ipod(text) == text
