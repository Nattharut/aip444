# Lab 10: Media Data URI Library

A small Python library that turns media files into Base64 Data URIs (`data:image/png;base64,iVBOR...`) and back, plus a command line tool that prints a file's Data URI. It supports 10 MIME types: PNG, JPEG, GIF, WebP and SVG images, MP3, WAV and OGG audio, MP4 and WebM video. Apart from Pydantic for the `DataURI` model, it uses only the standard library.

It was built test-first: the git history on the `lab-10` branch has each red phase (failing tests) committed before the code that makes it pass.

## Install

Python 3.10 or newer.

```bash
cd labs/lab-10
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

### CLI

```bash
python -m src.cli tests/fixtures/test.png
# data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAACklEQVR4nGMAAQAABQABDQottAAAAABJRU5ErkJggg==

python -m src.cli --help
```

On success it prints the Data URI and nothing else, so it can be piped or captured. On failure (no file, wrong number of arguments, unsupported extension, empty file, unreadable file) it prints one line to stderr and exits with code 1. `--help` prints the usage to stderr and exits with 0.

### Library

```python
import asyncio
from src import encode_file, encode_bytes, parse_data_uri, decode_to_bytes, decode_to_file

uri = asyncio.run(encode_file("photo.jpg"))   # DataURI(media_type=..., category=..., base64=..., raw=...)
uri.raw                                       # "data:image/jpeg;base64,/9j/4AAQ..."

encode_bytes(png_bytes, "image/png")
parse_data_uri("data:image/png;base64,iVBOR...").media_type   # MediaType.PNG
decode_to_bytes(uri.raw)                                      # the original bytes
asyncio.run(decode_to_file(uri.raw, "copy.jpg"))
```

`encode_file` and `decode_to_file` are async, as the starter stubs defined them; their file I/O runs in a thread with `asyncio.to_thread`.

What the parser accepts beyond the basic `data:<type>;base64,<payload>` form:

- whitespace around the URI, and line breaks or spaces inside the payload (Base64 wrapped at 76 characters, or pasted from an email),
- MIME parameters before `;base64,`, such as `data:image/svg+xml;charset=utf-8;base64,...`,
- the MIME type in any case (`IMAGE/PNG`), since RFC 2045 type names are case-insensitive.

File extensions are matched case-insensitively too, so `IMG_0001.JPG` is `image/jpeg`.

Every error is a `ValueError` (or `FileNotFoundError` for a missing file) whose message names the bad value: an unsupported MIME type or extension lists the supported ones.

One limit: a payload cut short by a multiple of 4 characters is still valid Base64, so it decodes to a shorter file instead of raising. Catching that would need format-specific checks (PNG chunk CRCs, MP4 box sizes and so on), which this library does not do.

## Tests

```bash
pytest
```

100 tests: 43 for encoding, 44 for decoding and 13 for the CLI. The per-type tests run once for each of the 10 MIME types through a parametrized fixture in `tests/conftest.py`. The CLI tests run `python -m src.cli` as a subprocess and check stdout, stderr and the exit code.

## Files

- `src/types.py`: the `MediaType` and `MediaCategory` enums, the `DataURI` Pydantic model, `EXTENSION_TO_MIME` and `get_category` (starter code), plus `media_type_from_mime`, which encode and decode share for the "Unsupported MIME type" error.
- `src/encode.py`: `encode_file` and `encode_bytes`.
- `src/decode.py`: `parse_data_uri`, `decode_to_bytes` and `decode_to_file`.
- `src/cli.py`: the command line tool.
- `tests/fixtures/`: one tiny real file per type. Eight come from [mathiasbynens/small](https://github.com/mathiasbynens/small). That repo has no OGG file, so `test.ogg` is a 97-byte Ogg Opus stream with header pages and no audio, written by a short script; macOS `afinfo` reads it as mono 48 kHz Opus. `test.svg` was written by hand.
- `AGENTS.md`: project context for the coding agent.
