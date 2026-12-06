"""魔数嗅探。扩展名会说谎，文件头不会。 / Magic-number sniffing. Extensions lie; file headers do not. / Magic-number sniffing. Extensions lie; file headers do not."""
from __future__ import annotations

from typing import Optional, Tuple

# (offset, bytes, 名称)  / (offset, bytes, name)  / (offset, bytes, name)
MAGIC: Tuple[Tuple[int, bytes, str], ...] = (
    (0, b"PK\x03\x04", "zip"),
    (0, b"PK\x05\x06", "zip-empty"),
    (0, b"%PDF-", "pdf"),
    (0, b"\x89PNG\r\n\x1a\n", "png"),
    (0, b"GIF87a", "gif"),
    (0, b"GIF89a", "gif"),
    (0, b"\xff\xd8\xff", "jpeg"),
    (0, b"BM", "bmp"),
    (0, b"II*\x00", "tiff"),
    (0, b"MM\x00*", "tiff"),
    (0, b"fLaC", "flac"),
    (0, b"ID3", "mp3"),
    (0, b"8BPS", "psd"),
    (0, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "ole"),
    (0, b"MThd", "midi"),
    (0, b"\x1aE\xdf\xa3", "ebml"),
    (0, b"FLV\x01", "flv"),
    (0, b"glTF", "glb"),
    (0, b"{\\rtf", "rtf"),
    (0, b"\xff\xfe", "utf16le"),
    (0, b"\xfe\xff", "utf16be"),
    (0, b"\xef\xbb\xbf", "utf8bom"),
    (0, b"MSCF", "cab"),
    (4, b"ftypqt", "mov"),
    (4, b"ftyp", "mp4"),
    (0, b"RIFF", "riff"),
    (0, b"4C\x00\x00\x00\x00\x01\x14", "lnk"),
)


def sniff(head: bytes) -> str:
    for offset, magic, name in MAGIC:
        if head[offset:offset + len(magic)] == magic:
            # RIFF 家族再细分  / RIFF family sub-typing  / RIFF family sub-typing
            if name == "riff" and len(head) >= 12:
                form = head[8:12]
                if form == b"WAVE":
                    return "wav"
                if form == b"AVI ":
                    return "avi"
                if form == b"WEBP":
                    return "webp"
            return name
    return "unknown"
