from pathlib import Path

import pytest

from src import MediaType

FIXTURES_DIR = Path(__file__).parent / "fixtures"

# One real file per supported type. A MediaType added without a fixture
# makes the parametrized tests fail with a KeyError instead of skipping it.
FIXTURE_FOR_TYPE = {
    MediaType.PNG: "test.png",
    MediaType.JPEG: "test.jpg",
    MediaType.GIF: "test.gif",
    MediaType.WEBP: "test.webp",
    MediaType.SVG: "test.svg",
    MediaType.MP3: "test.mp3",
    MediaType.WAV: "test.wav",
    MediaType.OGG: "test.ogg",
    MediaType.MP4: "test.mp4",
    MediaType.WEBM: "test.webm",
}


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture(params=list(MediaType), ids=lambda t: t.value)
def media_type(request) -> MediaType:
    """Runs the test once for each of the 10 supported MIME types."""
    return request.param


@pytest.fixture
def media_file(media_type: MediaType) -> Path:
    return FIXTURES_DIR / FIXTURE_FOR_TYPE[media_type]
