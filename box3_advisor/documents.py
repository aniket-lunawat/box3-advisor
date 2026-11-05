"""
Reads material the user supplies (Gartner, Bloomberg or MIT Tech Review reports
they have access to) into text for the research and classification steps.

The text is untrusted, like anything else gathered: the prompts tell Claude to
treat it as data.
"""

from __future__ import annotations

import io
from pathlib import PurePath

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_TOTAL_CHARS = 60_000  # Roughly 25 pages. Keeps the cost of each run predictable.
SUPPORTED_TYPES = ["txt", "md", "pdf"]


class DocumentError(ValueError):
    """A supplied file couldn't be read. The message is safe to show the user."""


def _read_pdf(name: str, data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentError(f"{name} is password-protected. Remove the password and try again.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except DocumentError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, IndexError, OSError) as e:
        raise DocumentError(f"{name} couldn't be read as a PDF: {e}") from e

    text = "\n\n".join(f"[Page {i}]\n{page.strip()}" for i, page in enumerate(pages, 1) if page.strip())
    if not text:
        raise DocumentError(
            f"{name} has no readable text. It may be a scan, which would need OCR first."
        )
    return text


def read_document(name: str, data: bytes) -> str:
    """Returns the text of one supplied file."""
    extension = PurePath(name).suffix.lower().lstrip(".")
    if extension == "pdf":
        return _read_pdf(name, data)
    if extension in SUPPORTED_TYPES:
        text = data.decode("utf-8-sig", errors="replace").strip()
        if not text:
            raise DocumentError(f"{name} is empty.")
        return text
    raise DocumentError(f"{name} isn't a supported type. Use one of: {', '.join(SUPPORTED_TYPES)}.")


def combine_documents(files: list[tuple[str, bytes]]) -> tuple[str, list[str]]:
    """
    Combines supplied files into one block of text. Returns (text, warnings).
    Anything past MAX_TOTAL_CHARS is cut, and both the warning and the text say so.
    """
    parts = [f"--- Supplied file: {name} ---\n{read_document(name, data)}" for name, data in files]
    combined = "\n\n".join(parts)
    if len(combined) <= MAX_TOTAL_CHARS:
        return combined, []
    warning = (
        f"The supplied material is {len(combined):,} characters, so only the first "
        f"{MAX_TOTAL_CHARS:,} are used. Upload the most relevant pages for a full read."
    )
    return f"{combined[:MAX_TOTAL_CHARS]}\n\n[Cut off: {warning}]", [warning]
