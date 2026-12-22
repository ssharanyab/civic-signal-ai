"""Checks uploads by their contents, never by the file name or claimed type."""

import io
from dataclasses import dataclass

from PIL import Image, ImageOps

MB = 1024 * 1024
MAX_FILES = 4
# Gemini limits the size of a request with inline files, so cap the total.
MAX_TOTAL_BYTES = 14 * MB
MAX_PIXELS = 50_000_000
IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


class MediaError(ValueError):
    pass


@dataclass(frozen=True)
class CheckedMedia:
    kind: str
    mime_type: str
    extension: str
    data: bytes


def check_media(data: bytes) -> CheckedMedia:
    if not data:
        raise MediaError("The file is empty.")
    head = data[:12]

    if head[4:8] == b"ftyp":
        if head[8:12] == b"qt  ":
            return CheckedMedia("video", "video/quicktime", "mov", data)
        if head[8:11] in {b"M4A", b"M4B"}:
            raise MediaError("M4A voice notes are not supported. Use WAV, MP3, OGG or FLAC.")
        if head[8:12] in {b"heic", b"heix", b"mif1", b"avif"}:
            raise MediaError("HEIC and AVIF photos are not supported. Use JPEG, PNG or WebP.")
        return CheckedMedia("video", "video/mp4", "mp4", data)
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return CheckedMedia("video", "video/webm", "webm", data)
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return CheckedMedia("audio", "audio/wav", "wav", data)
    if head[:4] == b"OggS":
        return CheckedMedia("audio", "audio/ogg", "ogg", data)
    if head[:4] == b"fLaC":
        return CheckedMedia("audio", "audio/flac", "flac", data)
    if head[:3] == b"ID3" or head[:2] in {b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"}:
        return CheckedMedia("audio", "audio/mp3", "mp3", data)
    return _check_image(data)


def _check_image(data: bytes) -> CheckedMedia:
    try:
        with Image.open(io.BytesIO(data), formats=list(IMAGE_FORMATS)) as image:
            if image.width * image.height > MAX_PIXELS:
                raise MediaError("The photo has too many pixels.")
            # Re-encoding proves it is a real image and drops EXIF, which can hold the
            # citizen's home location or device details.
            clean = ImageOps.exif_transpose(image).convert("RGB")
            clean.info.clear()
            out = io.BytesIO()
            clean.save(out, "JPEG", quality=90)
    except MediaError:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise MediaError(
            "Unsupported file. Use JPEG, PNG or WebP photos; MP4, MOV or WebM video; "
            "WAV, MP3, OGG or FLAC audio."
        ) from error
    return CheckedMedia("image", "image/jpeg", "jpg", out.getvalue())
