# src/cli.py
"""Print a media file as a Base64 Data URI: python -m src.cli <file>"""
import asyncio
import sys

from . import EXTENSION_TO_MIME, encode_file

USAGE = (
    "Usage: python -m src.cli <file>\n"
    "Prints the file as a Base64 Data URI on stdout.\n"
    f"Supported extensions: {', '.join(EXTENSION_TO_MIME)}"
)


def main(argv: list[str]) -> int:
    """
    Run the CLI with the arguments after the program name.

    Args:
        argv: Command line arguments, e.g. sys.argv[1:]

    Returns:
        The exit code: 0 on success or --help, 1 on any error
    """
    if argv in (["-h"], ["--help"]):
        print(USAGE, file=sys.stderr)
        return 0
    if len(argv) != 1:
        print(USAGE, file=sys.stderr)
        return 1

    file_path = argv[0]
    try:
        result = asyncio.run(encode_file(file_path))
    except FileNotFoundError:
        print(f"Error: file not found: {file_path}", file=sys.stderr)
        return 1
    # OSError covers a directory or an unreadable file; ValueError covers an
    # unsupported extension or an empty file. Anything else is a bug and
    # should show its traceback.
    except (OSError, ValueError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1

    print(result.raw)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
