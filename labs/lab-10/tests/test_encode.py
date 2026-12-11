import asyncio
import base64
import shutil
from pathlib import Path

import pytest

from src import (
    DataURI,
    MediaCategory,
    MediaType,
    decode_to_bytes,
    encode_bytes,
    encode_file,
)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


# encode_file


def test_encode_file_png_fields(fixtures_dir: Path):
    path = fixtures_dir / "test.png"
    expected = b64(path.read_bytes())

    result = asyncio.run(encode_file(path))

    assert isinstance(result, DataURI)
    assert result.media_type is MediaType.PNG
    assert result.category is MediaCategory.IMAGE
    assert result.base64 == expected
    assert result.raw == f"data:image/png;base64,{expected}"


def test_encode_file_every_supported_type(media_type: MediaType, media_file: Path):
    result = asyncio.run(encode_file(media_file))

    assert result.media_type is media_type
    assert result.category.value == media_type.value.split("/")[0]
    assert result.raw.startswith(f"data:{media_type.value};base64,")
    assert result.base64 == b64(media_file.read_bytes())


def test_encode_file_accepts_jpeg_extension(fixtures_dir: Path, tmp_path: Path):
    path = tmp_path / "photo.jpeg"
    shutil.copy(fixtures_dir / "test.jpg", path)

    result = asyncio.run(encode_file(path))

    assert result.media_type is MediaType.JPEG
    assert result.raw.startswith("data:image/jpeg;base64,")


def test_encode_file_accepts_str_path(fixtures_dir: Path):
    result = asyncio.run(encode_file(str(fixtures_dir / "test.gif")))

    assert result.media_type is MediaType.GIF


def test_encode_file_svg_keeps_exact_text(fixtures_dir: Path):
    path = fixtures_dir / "test.svg"

    result = asyncio.run(encode_file(path))

    assert result.raw.startswith("data:image/svg+xml;base64,")
    decoded = base64.b64decode(result.base64)
    assert decoded == path.read_bytes()
    assert decoded.decode("utf-8").startswith("<svg ")


def test_encode_then_decode_round_trip(media_file: Path):
    result = asyncio.run(encode_file(media_file))

    assert decode_to_bytes(result.raw) == media_file.read_bytes()


def test_encode_file_missing_file_raises(tmp_path: Path):
    path = tmp_path / "missing.png"

    with pytest.raises(FileNotFoundError, match="missing.png"):
        asyncio.run(encode_file(path))


def test_encode_file_unsupported_extension_raises(tmp_path: Path):
    path = tmp_path / "image.bmp"
    path.write_bytes(b"BM\x00\x00")

    with pytest.raises(ValueError, match=r"\.?bmp"):
        asyncio.run(encode_file(path))


def test_encode_file_without_extension_raises(fixtures_dir: Path, tmp_path: Path):
    path = tmp_path / "image"
    shutil.copy(fixtures_dir / "test.png", path)

    with pytest.raises(ValueError, match="(?i)extension"):
        asyncio.run(encode_file(path))


def test_encode_file_empty_file_raises(tmp_path: Path):
    path = tmp_path / "empty.png"
    path.write_bytes(b"")

    with pytest.raises(ValueError, match="(?i)empty"):
        asyncio.run(encode_file(path))


# encode_bytes


def test_encode_bytes_png_fields(fixtures_dir: Path):
    data = (fixtures_dir / "test.png").read_bytes()

    result = encode_bytes(data, "image/png")

    assert isinstance(result, DataURI)
    assert result.media_type is MediaType.PNG
    assert result.category is MediaCategory.IMAGE
    assert result.base64 == b64(data)
    assert result.raw == f"data:image/png;base64,{b64(data)}"


def test_encode_bytes_every_supported_type(media_type: MediaType, media_file: Path):
    data = media_file.read_bytes()

    result = encode_bytes(data, media_type.value)

    assert result.media_type is media_type
    assert result.raw == f"data:{media_type.value};base64,{b64(data)}"


def test_encode_bytes_unsupported_mime_raises():
    with pytest.raises(ValueError, match="image/bmp"):
        encode_bytes(b"BM\x00\x00", "image/bmp")


def test_encode_bytes_empty_data_raises():
    with pytest.raises(ValueError, match="(?i)empty"):
        encode_bytes(b"", "image/png")


# Edge cases


def test_encode_file_uppercase_extension(fixtures_dir: Path, tmp_path: Path):
    # Cameras and Windows tools often write IMG_0001.JPG.
    path = tmp_path / "IMG_0001.JPG"
    shutil.copy(fixtures_dir / "test.jpg", path)

    result = asyncio.run(encode_file(path))

    assert result.media_type is MediaType.JPEG
    assert result.raw.startswith("data:image/jpeg;base64,")


def test_encode_file_path_with_spaces_and_symbols(fixtures_dir: Path, tmp_path: Path):
    folder = tmp_path / "my photos & clips"
    folder.mkdir()
    path = folder / "summer trip (1).png"
    shutil.copy(fixtures_dir / "test.png", path)

    result = asyncio.run(encode_file(path))

    assert result.media_type is MediaType.PNG
    assert decode_to_bytes(result.raw) == path.read_bytes()
