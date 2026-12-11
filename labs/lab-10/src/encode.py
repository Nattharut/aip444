# src/encode.py
import asyncio
import base64
from pathlib import Path
from .types import (
    EXTENSION_TO_MIME,
    DataURI,
    MediaType,
    get_category,
    media_type_from_mime,
)


def _media_type_for_path(path: Path) -> MediaType:
    """Map a file's extension to its MIME type, or raise ValueError naming it."""
    # Lower-case so IMG_0001.JPG maps like photo.jpg.
    extension = path.suffix.lstrip(".").lower()
    if not extension:
        raise ValueError(f"Cannot tell the media type of {path}: it has no file extension")
    if extension not in EXTENSION_TO_MIME:
        supported = ", ".join(f".{ext}" for ext in EXTENSION_TO_MIME)
        raise ValueError(
            f"Unsupported file extension '.{extension}' for {path}. "
            f"Supported extensions: {supported}"
        )
    return EXTENSION_TO_MIME[extension]


async def encode_file(file_path: str | Path) -> DataURI:
    """
    Read a media file from disk and return it as a
    Data URI.

    Args:
        file_path: Path to the media file

    Returns:
        A DataURI object with the encoded content

    Raises:
        FileNotFoundError: If the file doesn't exist
        ValueError: If the file extension is unsupported
        ValueError: If the file is empty (0 bytes)
    """
    path = Path(file_path)
    # Check the extension first so an unsupported file is never read.
    media_type = _media_type_for_path(path)
    # Read raw bytes for every type, SVG included: reading SVG as text and
    # re-encoding it could change its encoding or line endings.
    data = await asyncio.to_thread(path.read_bytes)
    if not data:
        raise ValueError(f"File is empty (0 bytes): {path}")
    return encode_bytes(data, media_type.value)


def encode_bytes(
    data: bytes, mime_type: str
) -> DataURI:
    """
    Encode raw bytes as a Data URI with the given
    MIME type.

    Args:
        data: The raw binary data
        mime_type: A valid MIME type string

    Returns:
        A DataURI object

    Raises:
        ValueError: If the MIME type is unsupported
        ValueError: If the data is empty
    """
    media_type = media_type_from_mime(mime_type)
    if not data:
        raise ValueError("Cannot encode empty data (0 bytes)")
    payload = base64.b64encode(data).decode("ascii")
    return DataURI(
        media_type=media_type,
        category=get_category(media_type),
        base64=payload,
        raw=f"data:{media_type.value};base64,{payload}",
    )
