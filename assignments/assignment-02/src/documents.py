"""Read PDF and DOCX files into clean text, plus the metadata the pipeline needs from them."""
import hashlib
import logging
import re
import sys
from datetime import date, datetime
from pathlib import Path

import config
from runtime import AppError

MIN_PDF_CHARS = 200

# pypdf logs its own warnings ("invalid pdf header") before raising; the
# AppError below already says what went wrong, in one line.
logging.getLogger("pypdf").setLevel(logging.ERROR)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+", re.IGNORECASE)


def read_document(path):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text, pages, pdf_created = _read_pdf(path)
        kind = "pdf"
    elif suffix == ".docx":
        text, pages, pdf_created = _read_docx(path), 1, None
        kind = "docx"
    else:
        raise AppError(f"Unsupported file type {path.suffix or '(none)'!r} for {path.name}. Supported types: .pdf, .docx")
    text = _normalize(text)
    truncated = len(text) > config.MAX_DOC_CHARS
    if truncated:
        text = text[:config.MAX_DOC_CHARS]
    return {"text": text, "pages": pages, "char_count": len(text), "truncated": truncated,
            "pdf_created": pdf_created, "type": kind}


def _normalize(text):
    text = re.sub(r"[ \t]+", " ", text)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip()


def _read_pdf(path):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    if not path.is_file():
        raise AppError(f"File not found: {path}")
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted and not reader.decrypt(""):
            raise AppError(f"{path.name} is password-protected")
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        pages = len(reader.pages)
    except AppError:
        raise
    except (PyPdfError, Exception) as exc:
        raise AppError(f"{path.name} is not a readable PDF ({type(exc).__name__})") from exc
    if len(text.strip()) < MIN_PDF_CHARS:
        raise AppError(f"{path.name} has no text layer (scanned image?). Export it as text-based PDF or use OCR first")
    return text, pages, _pdf_created(reader)


def _pdf_created(reader):
    # Malformed CreationDate strings are common in browser and scanner output.
    try:
        created = reader.metadata.creation_date
    except Exception:
        return None
    if not isinstance(created, datetime):
        return None
    if created.tzinfo is not None:
        created = created.astimezone()
    return created.date()


def _read_docx(path):
    import docx

    if not path.is_file():
        raise AppError(f"File not found: {path}")
    try:
        document = docx.Document(str(path))
    except Exception as exc:
        raise AppError(f"{path.name} is not a readable DOCX ({type(exc).__name__})") from exc
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    text = "\n".join(parts)
    if not text.strip():
        raise AppError(f"{path.name} contains no text")
    return text


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def capture_date(path, pdf_created, today):
    """When the page was captured, which is what "3 days ago" is relative to.

    Browser "Save as PDF" writes CreationDate at capture time, so it beats the
    file's mtime (which a copy or download can reset).
    """
    if pdf_created:
        return pdf_created, "pdf_metadata"
    try:
        return date.fromtimestamp(Path(path).stat().st_mtime), "file_mtime"
    except OSError:
        return today, "extraction_date"


def _unique(items):
    return list(dict.fromkeys(items))


def find_emails(text):
    return _unique(EMAIL_RE.findall(text))


def find_urls(text):
    return _unique(url.rstrip(".,;:!?") for url in URL_RE.findall(text))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python src/documents.py <file>", file=sys.stderr)
        sys.exit(2)
    try:
        doc = read_document(sys.argv[1])
        cap, source = capture_date(sys.argv[1], doc["pdf_created"], config.today())
    except AppError as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    print(f"type: {doc['type']}")
    print(f"pages: {doc['pages']}")
    print(f"chars: {doc['char_count']}")
    print(f"truncated: {doc['truncated']}")
    print(f"pdf_created: {doc['pdf_created']}")
    print(f"capture date: {cap} ({source})")
    print(f"emails: {find_emails(doc['text'])}")
    print(f"urls: {find_urls(doc['text'])}")
    print("---")
    print(doc["text"][:800])
