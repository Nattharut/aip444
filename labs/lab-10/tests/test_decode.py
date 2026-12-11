import asyncio
import base64
from pathlib import Path

import pytest

from src import (
    DataURI,
    MediaCategory,
    MediaType,
    decode_to_bytes,
    decode_to_file,
    parse_data_uri,
)

PNG_PREFIX = "data:image/png;base64,"


def make_uri(data: bytes, mime: str) -> str:
    """Builds a Data URI with the standard library, so these tests do not depend on encode.py."""
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


# parse_data_uri


def test_parse_png_fields(fixtures_dir: Path):
    data = (fixtures_dir / "test.png").read_bytes()
    payload = base64.b64encode(data).decode("ascii")
    uri = PNG_PREFIX + payload

    result = parse_data_uri(uri)

    assert isinstance(result, DataURI)
    assert result.media_type is MediaType.PNG
    assert result.category is MediaCategory.IMAGE
    assert result.base64 == payload
    assert result.raw == uri


def test_parse_every_supported_type(media_type: MediaType, media_file: Path):
    uri = make_uri(media_file.read_bytes(), media_type.value)

    result = parse_data_uri(uri)

    assert result.media_type is media_type
    assert result.category.value == media_type.value.split("/")[0]
    assert result.raw == uri


def test_parse_missing_data_prefix_raises():
    with pytest.raises(ValueError, match="data:"):
        parse_data_uri("image/png;base64,iVBORw0KGgo=")


def test_parse_missing_base64_marker_raises():
    with pytest.raises(ValueError, match=";base64,"):
        parse_data_uri("data:image/png,iVBORw0KGgo=")


def test_parse_unsupported_mime_raises():
    with pytest.raises(ValueError, match="image/bmp"):
        parse_data_uri("data:image/bmp;base64,Qk0AAA==")


def test_parse_invalid_base64_characters_raises():
    with pytest.raises(ValueError, match="(?i)invalid base64"):
        parse_data_uri(PNG_PREFIX + "not*valid*base64!")


def test_parse_empty_payload_raises():
    with pytest.raises(ValueError, match="(?i)empty"):
        parse_data_uri(PNG_PREFIX)


# decode_to_bytes


def test_decode_to_bytes_every_supported_type(media_type: MediaType, media_file: Path):
    data = media_file.read_bytes()

    assert decode_to_bytes(make_uri(data, media_type.value)) == data


def test_decode_svg_gives_back_the_text(fixtures_dir: Path):
    path = fixtures_dir / "test.svg"

    decoded = decode_to_bytes(make_uri(path.read_bytes(), "image/svg+xml"))

    assert decoded.decode("utf-8") == path.read_text(encoding="utf-8")


def test_decode_to_bytes_invalid_uri_raises():
    with pytest.raises(ValueError):
        decode_to_bytes("not a data uri")


# decode_to_file


def test_decode_to_file_writes_original_bytes(
    media_type: MediaType, media_file: Path, tmp_path: Path
):
    data = media_file.read_bytes()
    out = tmp_path / f"out-{media_file.name}"

    result = asyncio.run(decode_to_file(make_uri(data, media_type.value), out))

    assert result is None
    assert out.read_bytes() == data


def test_decode_to_file_invalid_uri_writes_nothing(tmp_path: Path):
    out = tmp_path / "out.png"

    with pytest.raises(ValueError):
        asyncio.run(decode_to_file(PNG_PREFIX + "not*valid*base64!", out))

    assert not out.exists()


# Edge cases


def test_parse_accepts_line_breaks_in_base64(fixtures_dir: Path):
    # MIME tools wrap Base64 at 76 characters, and copy-paste keeps the breaks.
    data = (fixtures_dir / "test.mp4").read_bytes()
    payload = base64.b64encode(data).decode("ascii")
    wrapped = "\n".join(payload[i:i + 76] for i in range(0, len(payload), 76))
    wrapped = wrapped.replace("\n", "\r\n", 1)

    result = parse_data_uri(f"data:video/mp4;base64,{wrapped}")

    assert result.base64 == payload
    assert decode_to_bytes(f"data:video/mp4;base64,{wrapped}") == data


def test_parse_accepts_spaces_and_surrounding_whitespace(fixtures_dir: Path):
    data = (fixtures_dir / "test.png").read_bytes()
    payload = base64.b64encode(data).decode("ascii")
    spaced = " ".join(payload[i:i + 10] for i in range(0, len(payload), 10))
    uri = f"  {PNG_PREFIX}{spaced}\n"

    result = parse_data_uri(uri)

    assert result.base64 == payload
    assert result.raw == uri.strip()
    assert decode_to_bytes(uri) == data


def test_parse_ignores_mime_parameters(fixtures_dir: Path):
    # Browsers and SVG tools often add a charset to SVG Data URIs.
    data = (fixtures_dir / "test.svg").read_bytes()
    payload = base64.b64encode(data).decode("ascii")
    uri = f"data:image/svg+xml;charset=utf-8;base64,{payload}"

    result = parse_data_uri(uri)

    assert result.media_type is MediaType.SVG
    assert result.raw == uri
    assert decode_to_bytes(uri) == data


def test_parse_mime_type_is_case_insensitive(fixtures_dir: Path):
    # RFC 2045: type and subtype names are case-insensitive.
    data = (fixtures_dir / "test.png").read_bytes()

    result = parse_data_uri(make_uri(data, "IMAGE/PNG"))

    assert result.media_type is MediaType.PNG


def test_parse_truncated_base64_raises(fixtures_dir: Path):
    payload = base64.b64encode((fixtures_dir / "test.png").read_bytes()).decode("ascii")
    # 3 characters short leaves a length that is not a multiple of 4.
    truncated = payload[:-3]

    with pytest.raises(ValueError, match="(?i)invalid base64"):
        parse_data_uri(PNG_PREFIX + truncated)
