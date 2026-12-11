# src/decode.py
import asyncio
import base64
import binascii
from pathlib import Path
from .types import DataURI, get_category, media_type_from_mime

_SCHEME = "data:"
_BASE64_MARKER = ";base64,"


def _parse(uri: str) -> tuple[DataURI, bytes]:
    """Parse and decode in one pass, so decode_to_bytes does not decode twice."""
    uri = uri.strip()
    if not uri.startswith(_SCHEME):
        raise ValueError(
            f"Not a Data URI: it must start with 'data:', got {uri[:30]!r}"
        )

    header, marker, payload = uri[len(_SCHEME):].partition(_BASE64_MARKER)
    if not marker:
        raise ValueError(
            "Data URI is missing the ';base64,' marker. "
            "Only Base64-encoded Data URIs are supported."
        )

    # Parameters such as ;charset=utf-8 sit between the MIME type and
    # ;base64, and do not change the type.
    media_type = media_type_from_mime(header.split(";", 1)[0])

    # Base64 wrapped at 76 characters, or pasted from an email or a log,
    # carries line breaks and spaces that are not part of the data.
    payload = "".join(payload.split())
    if not payload:
        raise ValueError("Data URI has an empty Base64 payload")
    try:
        # validate=True rejects characters outside the Base64 alphabet
        # instead of silently skipping them.
        data = base64.b64decode(payload, validate=True)
    except binascii.Error as err:
        raise ValueError(f"Invalid Base64 payload: {err}") from err

    parsed = DataURI(
        media_type=media_type,
        category=get_category(media_type),
        base64=payload,
        raw=uri,
    )
    return parsed, data


def parse_data_uri(uri: str) -> DataURI:
    """
    Parse a Data URI string into its components.

    Surrounding whitespace is ignored, whitespace inside the Base64 payload
    is removed, MIME parameters such as ";charset=utf-8" are accepted and
    the MIME type is matched case-insensitively. `base64` holds the cleaned
    payload; `raw` holds the URI as given, minus surrounding whitespace.

    Args:
        uri: A complete Data URI string
            (e.g. "data:image/png;base64,iVBOR...")

    Returns:
        A DataURI object with parsed components

    Raises:
        ValueError: If the string is not a valid Data URI
        ValueError: If the MIME type is unsupported
        ValueError: If the Base64 content is invalid
    """
    parsed, _ = _parse(uri)
    return parsed


def decode_to_bytes(uri: str) -> bytes:
    """
    Decode a Data URI string back into raw binary data.

    Args:
        uri: A complete Data URI string

    Returns:
        The decoded binary data

    Raises:
        ValueError: If the URI is invalid
    """
    _, data = _parse(uri)
    return data


async def decode_to_file(
    uri: str, output_path: str | Path
) -> None:
    """
    Decode a Data URI and write the result to a file.

    Args:
        uri: A complete Data URI string
        output_path: Where to write the decoded file

    Raises:
        ValueError: If the URI is invalid
    """
    # Decode before opening the file, so an invalid URI leaves nothing on disk.
    data = decode_to_bytes(uri)
    await asyncio.to_thread(Path(output_path).write_bytes, data)
