"""Lyrics normalization for iPod's on-device database."""

from __future__ import annotations

import re
import unicodedata

# iPod Classic displays the Lyrics MHOD as plain text.  LRC timestamps and
# header fields are useful in media tags, but some firmware treats them as an
# invalid lyrics payload in iTunesDB.
_TIMESTAMP = re.compile(r"\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\]")
_LRC_META = re.compile(
    r"^\[(?:ar|al|ti|by|offset|re|ve|length|au|id|tool):.*?\]\s*$",
    re.IGNORECASE,
)


def lyrics_for_ipod(value: str | None) -> str:
    """Return a firmware-friendly, timestamp-free lyrics payload.

    Normal lyrics are returned unchanged.  LRC timestamp markers and common
    LRC metadata lines are removed, while the actual lyric text and all
    Unicode characters are preserved.
    """
    text = normalize_lyrics(value)
    if not text:
        return ""

    lines: list[str] = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if _LRC_META.match(raw_line.strip()):
            continue
        line = _TIMESTAMP.sub("", raw_line)
        lines.append(line.rstrip())

    # Do not create a blank MHOD for a file containing only LRC headers.
    return "\n".join(lines).strip()


def normalize_lyrics(value: str | None) -> str:
    """Repair editable lyrics before they are written to a media tag.

    iTunes expects valid Unicode text without embedded NULs or other control
    characters.  Keep line breaks and tabs, normalize equivalent Unicode
    spellings, and remove a trailing BOM that can otherwise become visible in
    some players.
    """
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFC", text).replace("\ufeff", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = "".join(
        char for char in text
        if char in "\n\r\t" or ord(char) >= 0x20
    )
    # Keep spaces inside a lyric line, but remove padding caused by CR/ID3
    # conversions so iTunes and the iPod render one consistent line layout.
    return "\n".join(line.rstrip() for line in cleaned.split("\n")).strip()
