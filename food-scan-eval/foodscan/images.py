"""Image preparation: fix rotation, shrink, and drop metadata (EXIF holds GPS location)."""

from __future__ import annotations

import io

from PIL import Image, ImageOps

# Claude downsizes anything bigger than this on the long edge anyway, so sending
# more only costs upload time.
MAX_LONG_EDGE = 1568
GPS_TAG = 0x8825


def prepare(path: str, max_long_edge: int = MAX_LONG_EDGE) -> tuple[bytes, str]:
    """Return (jpeg_bytes, media_type) ready to send. Metadata is not carried over."""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGB")
        im.thumbnail((max_long_edge, max_long_edge))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=90)
    return buf.getvalue(), "image/jpeg"


def has_location(path: str) -> bool:
    with Image.open(path) as im:
        return bool(im.getexif().get_ifd(GPS_TAG))


def strip_metadata(path: str) -> bool:
    """Rewrite the file in place with rotation applied and no EXIF. Returns True if it changed."""
    with Image.open(path) as im:
        fmt = im.format
        exif = im.getexif()
        if not exif and "exif" not in im.info:
            return False
        clean = ImageOps.exif_transpose(im)
        clean.load()
    params = {"quality": 95} if fmt == "JPEG" else {}
    clean.save(path, format=fmt, **params)
    return True
