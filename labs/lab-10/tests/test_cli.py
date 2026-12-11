import subprocess
import sys
from pathlib import Path

import pytest

from src import decode_to_bytes

LAB_DIR = Path(__file__).parent.parent


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    """Runs `python -m src.cli` as a separate process, the way a user would."""
    return subprocess.run(
        [sys.executable, "-m", "src.cli", *args],
        cwd=LAB_DIR,
        capture_output=True,
        text=True,
        timeout=30,
    )


# Success


@pytest.mark.parametrize(
    ("name", "prefix"),
    [
        ("test.png", "data:image/png;base64,"),
        ("test.jpg", "data:image/jpeg;base64,"),
        ("test.svg", "data:image/svg+xml;base64,"),
        ("test.mp3", "data:audio/mpeg;base64,"),
        ("test.webm", "data:video/webm;base64,"),
    ],
)
def test_cli_prints_data_uri(fixtures_dir: Path, name: str, prefix: str):
    result = run_cli(str(fixtures_dir / name))

    assert result.returncode == 0
    assert result.stdout.startswith(prefix)
    assert result.stderr == ""


def test_cli_prints_only_the_uri_on_one_line(fixtures_dir: Path):
    result = run_cli(str(fixtures_dir / "test.png"))

    assert result.stdout.endswith("\n")
    assert result.stdout.count("\n") == 1


def test_cli_output_decodes_to_the_original_file(fixtures_dir: Path):
    path = fixtures_dir / "test.mp4"

    result = run_cli(str(path))

    assert decode_to_bytes(result.stdout) == path.read_bytes()


def test_cli_help_prints_usage_and_exits_0():
    result = run_cli("--help")

    assert result.returncode == 0
    assert "usage" in result.stderr.lower()
    assert result.stdout == ""


# Errors: message on stderr, nothing on stdout, exit code 1, no traceback


def assert_clean_failure(result: subprocess.CompletedProcess[str]) -> None:
    assert result.returncode == 1
    assert result.stdout == ""
    assert "Traceback" not in result.stderr


def test_cli_no_arguments_prints_usage():
    result = run_cli()

    assert_clean_failure(result)
    assert "usage" in result.stderr.lower()


def test_cli_too_many_arguments_prints_usage(fixtures_dir: Path):
    result = run_cli(str(fixtures_dir / "test.png"), str(fixtures_dir / "test.jpg"))

    assert_clean_failure(result)
    assert "usage" in result.stderr.lower()


def test_cli_missing_file(tmp_path: Path):
    result = run_cli(str(tmp_path / "nonexistent.png"))

    assert_clean_failure(result)
    assert "nonexistent.png" in result.stderr


def test_cli_unsupported_extension(tmp_path: Path):
    path = tmp_path / "image.bmp"
    path.write_bytes(b"BM\x00\x00")

    result = run_cli(str(path))

    assert_clean_failure(result)
    assert ".bmp" in result.stderr


def test_cli_empty_file(tmp_path: Path):
    path = tmp_path / "empty.png"
    path.write_bytes(b"")

    result = run_cli(str(path))

    assert_clean_failure(result)
    assert "empty" in result.stderr.lower()
