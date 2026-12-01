"""Write user-editable metadata to local media files."""

from __future__ import annotations

import mimetypes
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import Any

from mutagen import File
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TALB, TDRC, TIT2, TPE1, USLT, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4Cover

from .lyrics import normalize_lyrics


def snapshot_media_tags(path: Path) -> tuple[str, Any]:
    """Capture editable tags so a failed device edit can be rolled back."""
    path = Path(path)
    if path.suffix.lower() in {".mp3", ".wav", ".aif", ".aiff"}:
        try:
            return "id3", deepcopy(ID3(str(path)))
        except ID3NoHeaderError:
            return "id3", ID3()
    audio = File(str(path), easy=False)
    if audio is None:
        raise ValueError(f"无法读取音频标签：{path.name}")
    return "mutagen", deepcopy(audio.tags)


def restore_media_tags(path: Path, snapshot: tuple[str, Any]) -> None:
    """Restore a snapshot made by :func:`snapshot_media_tags`."""
    path = Path(path)
    kind, tags = snapshot
    if kind == "id3":
        restored = deepcopy(tags)
        restored.save(str(path), v2_version=3)
        return
    audio = File(str(path), easy=False)
    if audio is None:
        raise ValueError(f"无法读取音频标签：{path.name}")
    audio.tags = deepcopy(tags)
    audio.save()


def normalize_release_date(value: str) -> str:
    """Accept YYYY, YYYY-MM, or YYYY-MM-DD and return a canonical value."""
    text = (value or "").strip()
    if not text:
        return ""
    parts = text.split("-")
    if len(parts) not in (1, 2, 3) or any(not p.isdigit() for p in parts):
        raise ValueError("发行日期必须是 YYYY、YYYY-MM 或 YYYY-MM-DD。")
    if len(parts[0]) != 4:
        raise ValueError("发行日期年份必须是 4 位数字。")
    if len(parts) > 1 and not 1 <= int(parts[1]) <= 12:
        raise ValueError("发行日期月份不正确。")
    if len(parts) > 2:
        try:
            date(int(parts[0]), int(parts[1]), int(parts[2]))
        except ValueError as exc:
            raise ValueError("发行日期不是有效的年月日。") from exc
    return "-".join(parts)


def read_lyrics_file(path: Path) -> str:
    """Decode common LRC encodings without losing CJK text."""
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别歌词文件编码，请保存为 UTF-8、UTF-16 或 GB18030。")


def write_media_tags(
    path: Path,
    *,
    title: str,
    artist: str,
    album: str,
    release_date: str = "",
    lyrics: str = "",
    cover_path: Path | None = None,
) -> None:
    """Write the common fields while retaining the container's tag format."""
    path = Path(path)
    release_date = normalize_release_date(release_date)
    lyrics = normalize_lyrics(lyrics)
    ext = path.suffix.lower()
    if ext == ".mp3" or ext in {".wav", ".aif", ".aiff"}:
        try:
            tags = ID3(str(path))
        except ID3NoHeaderError:
            # Mutagen requires an explicit empty tag for bare media files.
            # This is common for converted MP3s and is valid for ID3v2.3.
            tags = ID3()
        tags.delall("TIT2")
        tags.delall("TPE1")
        tags.delall("TALB")
        tags.delall("TDRC")
        tags.delall("USLT")
        # iTunes writes ID3v2.3 text as UTF-16.  UTF-8 (encoding=3) is a
        # v2.4 feature and is ignored by some iPod/iTunes readers.
        tags.add(TIT2(encoding=1, text=title))
        tags.add(TPE1(encoding=1, text=artist))
        tags.add(TALB(encoding=1, text=album))
        if release_date:
            tags.add(TDRC(encoding=1, text=release_date))
        if lyrics:
            tags.add(USLT(encoding=1, lang="eng", desc="", text=lyrics))
        if cover_path:
            data = cover_path.read_bytes()
            mime = mimetypes.guess_type(cover_path.name)[0] or "image/jpeg"
            tags.delall("APIC")
            tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=data))
        tags.save(str(path), v2_version=3)
        return

    audio = File(str(path), easy=False)
    if audio is None:
        raise ValueError(f"无法读取音频标签：{path.name}")

    if isinstance(audio, FLAC):
        audio["title"] = title
        audio["artist"] = artist
        audio["album"] = album
        if release_date:
            audio["date"] = release_date
        else:
            audio.pop("date", None)
        audio.pop("lyrics", None)
        if lyrics:
            audio["lyrics"] = lyrics
        if cover_path:
            picture = Picture(cover_path.read_bytes())
            picture.type = 3
            picture.mime = mimetypes.guess_type(cover_path.name)[0] or "image/jpeg"
            audio.clear_pictures()
            audio.add_picture(picture)
        audio.save()
        return

    if isinstance(audio, MP4):
        audio["\xa9nam"] = [title]
        audio["\xa9ART"] = [artist]
        audio["\xa9alb"] = [album]
        if release_date:
            audio["\xa9day"] = [release_date]
        else:
            audio.pop("\xa9day", None)
        # ©lyr is the native iTunes free-text lyrics atom.  The custom
        # com.apple.iTunes freeform atom is not shown by iTunes or iPod.
        audio.pop("©lyr", None)
        audio.pop("----:com.apple.iTunes:LYRICS", None)
        if lyrics:
            audio["©lyr"] = [lyrics]
        if cover_path:
            mime = mimetypes.guess_type(cover_path.name)[0] or "image/jpeg"
            image_type = MP4Cover.FORMAT_PNG if mime == "image/png" else MP4Cover.FORMAT_JPEG
            audio["covr"] = [MP4Cover(cover_path.read_bytes(), imageformat=image_type)]
        audio.save()
        return

    # Generic formats supported by mutagen's mapping (for example Ogg/Opus).
    audio["title"] = [title]
    audio["artist"] = [artist]
    audio["album"] = [album]
    if release_date:
        audio["date"] = [release_date]
    audio.pop("lyrics", None)
    if lyrics:
        audio["lyrics"] = [lyrics]
    audio.save()


def read_embedded_lyrics(path: Path) -> str:
    """Read the lyrics field using the same container-specific rules."""
    path = Path(path)
    if path.suffix.lower() in {".mp3", ".wav", ".aif", ".aiff"}:
        tags = ID3(str(path))
        frames = [frame for frame in tags.values() if isinstance(frame, USLT) and frame.text]
        frames.sort(key=lambda frame: (frame.lang != "eng", bool(frame.desc)))
        return str(frames[0].text) if frames else ""

    audio = File(str(path), easy=False)
    if audio is None:
        raise ValueError(f"无法读取音频标签：{path.name}")
    if isinstance(audio, MP4):
        values = audio.get("©lyr", [])
        return str(values[0]) if values else ""
    values = audio.get("lyrics", [])
    if isinstance(values, str):
        return values
    return str(values[0]) if values else ""

