# AGENTS.md

## Project

A Python library that encodes media files as Base64 Data URIs and decodes
them back. It supports 10 MIME types: PNG, JPEG, GIF, WebP and SVG images,
MP3, WAV and OGG audio, MP4 and WebM video.

## Tech Stack

- Python 3.10+ with type hints
- Pydantic v2 for the `DataURI` model
- pytest for tests
- Standard library only for the rest (`base64`, `pathlib`, `asyncio`)

## Structure

- `src/types.py`: `MediaType`, `MediaCategory`, `DataURI`, `EXTENSION_TO_MIME`, `get_category`
- `src/encode.py`: file or bytes to Data URI
- `src/decode.py`: Data URI to `DataURI`, bytes or a file
- `src/cli.py`: command line tool, run as `python -m src.cli <file>`
- `tests/`: pytest tests, one file per module
- `tests/fixtures/`: tiny real media files, one per supported type

## Commands

Run from `labs/lab-10` with the virtualenv active (`source .venv/bin/activate`):

- `pytest` runs every test
- `pytest tests/test_decode.py -k base64` runs a subset

## Conventions

- Do not change the public signatures in `src/encode.py` and `src/decode.py`;
  they are the contract the tests are written against.
- Every public function has a docstring that lists what it raises.
- Return values go through the `DataURI` Pydantic model, never a plain dict.
- Raise `ValueError` (or `FileNotFoundError` for missing files) with a message
  that names the bad input. Never swallow an error or return None on failure.
- SVG is text: encode its UTF-8 bytes as they are, do not re-read it as text.
- Do not edit a test to make it pass. If a test looks wrong, say so first.
- Run `pytest` before calling a task done.
