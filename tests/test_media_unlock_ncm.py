"""NCM container parsing regressions."""

from __future__ import annotations


def test_audio_starts_after_reserved_cover_frame(monkeypatch) -> None:
    from ipod_cli.media_unlock.formats import ncm

    class IdentityAes:
        def __init__(self, _key: bytes) -> None:
            pass

        def decrypt(self, data: bytes) -> bytes:
            return data

    monkeypatch.setattr(ncm, "AES128ECB", IdentityAes)
    monkeypatch.setattr(ncm, "pkcs7_unpad", lambda data: data)

    key = b"test-key"
    key_plain = b"x" * 17 + key
    key_block = bytes(value ^ ncm._XOR_KEY for value in key_plain)
    header = ncm._MAGIC + b"\x00\x00" + len(key_block).to_bytes(4, "little")
    metadata = (0).to_bytes(4, "little")
    cover = b"PNG"
    cover_frame = cover + b"\x00" * 13
    cover_header = (
        b"\x00" * 5
        + len(cover_frame).to_bytes(4, "little")
        + len(cover).to_bytes(4, "little")
    )
    audio = b"ID3\x04\x00\x00decoded audio"
    box = ncm.build_key_box(key)
    encrypted_audio = bytes(value ^ box[index & 0xFF] for index, value in enumerate(audio))
    container = header + key_block + metadata + cover_header + cover_frame + encrypted_audio

    result = ncm.NcmFormat().decrypt(container)

    assert result.data == audio
    assert result.cover == cover
