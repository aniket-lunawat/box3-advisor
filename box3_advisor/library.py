"""
The Box 3 knowledge library: course material first, then built-in summaries.

- Course material is whatever the user adds to `course_material/` (PDF, Markdown
  or text), such as readings handed out in class. That folder is ignored by git,
  because the files are usually copyrighted.
- Built-in summaries are the Markdown files in `knowledge/`, written by this
  tool in its own words and labelled that way.

Everything is split into passages (a section of a summary, or a page of a PDF)
and searched with SQLite's built-in full-text search, with English stemming, so
"retiring" also finds "retire". No outside service is involved.

Library text is untrusted data like any other evidence. The prompts that use it
say so.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Literal

from . import documents

PROJECT_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge"
MAX_PASSAGE_CHARS = 1800
COURSE_WEIGHT = 1.3  # Course material ranks above summaries on similar matches.
COURSE_TYPES = ("pdf", "md", "txt")

PassageKind = Literal["course", "summary"]

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
    "from", "how", "i", "in", "into", "is", "it", "its", "of", "on", "or", "our",
    "should", "that", "the", "their", "this", "to", "we", "what", "when", "which",
    "who", "why", "will", "with", "you", "your",
}

# A few everyday words the library's entries phrase differently. The agent can
# also rephrase its own searches, so this only covers common gaps.
_RELATED_TERMS = {
    "abandon": ("retire", "sunset", "forget"),
    "obsolete": ("retire", "declining"),
    "outdated": ("retire", "forget", "declining"),
    "kill": ("stop", "criteria"),
    "roi": ("return", "value", "financial"),
    "worth": ("value", "return"),
    "profit": ("value", "income"),
    "money": ("value", "financial", "return"),
    "rollout": ("scale", "adoption"),
    "trend": ("signal",),
    "vendor": ("buy",),
}


def course_dir() -> Path:
    configured = os.environ.get("BOX3_COURSE_DIR", "").strip()
    return Path(configured) if configured else PROJECT_ROOT / "course_material"


@dataclass(frozen=True)
class Passage:
    key: str  # Stable across runs, e.g. "summary:weak_signals#3" or "course:<file>#p4"
    kind: PassageKind
    title: str  # The entry the passage belongs to
    section: str  # A heading, or "Page 4"
    source: str  # How to cite it
    page: int | None
    text: str

    @property
    def label(self) -> str:
        where = f", page {self.page}" if self.page else f", {self.section}"
        kind = "course material" if self.kind == "course" else "built-in summary"
        return f"{self.title}{where} ({kind})"


def _split_long(text: str, limit: int = MAX_PASSAGE_CHARS) -> list[str]:
    """Splits at paragraph breaks so no part is much longer than `limit`."""
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for paragraph in re.split(r"\n\s*\n", text):
        if current and len(current) + len(paragraph) > limit:
            parts.append(current.strip())
            current = ""
        current += paragraph + "\n\n"
    if current.strip():
        parts.append(current.strip())
    return parts


def _front_matter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not match:
        return {}, text
    fields = {}
    for line in match.group(1).splitlines():
        name, _, value = line.partition(":")
        if value:
            fields[name.strip()] = value.strip()
    return fields, text[match.end():]


def _markdown_passages(path: Path, kind: PassageKind) -> list[Passage]:
    fields, body = _front_matter(path.read_text(encoding="utf-8"))
    title = fields.get("title") or path.stem.replace("_", " ")
    source = fields.get("based_on") or path.name
    passages = []
    sections = re.split(r"^## +", body, flags=re.M)
    intro = sections[0].strip()
    named = [("Overview", intro)] if intro else []
    for section in sections[1:]:
        heading, _, content = section.partition("\n")
        named.append((heading.strip(), content.strip()))
    for heading, content in named:
        if not content:
            continue
        for i, part in enumerate(_split_long(content)):
            passages.append(Passage(
                key=f"{kind}:{path.stem}#{len(passages) + 1}",
                kind=kind,
                title=title,
                section=heading if i == 0 else f"{heading} (continued)",
                source=source,
                page=None,
                text=part,
            ))
    return passages


def _strip_repeated_lines(pages: list[str]) -> list[str]:
    """Drops headers and footers: lines that repeat on most pages of a PDF."""
    if len(pages) < 3:
        return pages
    # Footers often carry a page counter ("3/10"), so compare lines with their digits masked.
    def shape(line: str) -> str:
        return re.sub(r"\d+", "#", line.strip())

    counts = Counter(s for page in pages for s in {shape(l) for l in page.splitlines() if l.strip()})
    repeated = {s for s, n in counts.items() if n > len(pages) / 2 and len(s) > 3}
    return ["\n".join(l for l in page.splitlines() if shape(l) not in repeated).strip() for page in pages]


def _pdf_passages(path: Path) -> list[Passage]:
    text = documents.read_document(path.name, path.read_bytes())
    numbered = re.findall(r"\[Page (\d+)\]\n(.*?)(?=\n\n\[Page \d+\]\n|\Z)", text, re.S)
    pages = _strip_repeated_lines([body for _, body in numbered])
    passages = []
    for (number, _), body in zip(numbered, pages):
        for part in _split_long(body):
            if part:
                passages.append(Passage(
                    key=f"course:{path.name}#p{number}-{len(passages) + 1}",
                    kind="course",
                    title=path.stem,
                    section=f"Page {number}",
                    source=path.name,
                    page=int(number),
                    text=part,
                ))
    return passages


def _course_passages(path: Path) -> list[Passage]:
    if path.suffix.lower() == ".pdf":
        return _pdf_passages(path)
    return _markdown_passages(path, "course")


def _search_terms(query: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _STOPWORDS]
    terms = list(words)
    for word in words:
        terms.extend(_RELATED_TERMS.get(word, ()))
    return list(dict.fromkeys(terms))


class Library:
    """An in-memory index over the library's files. Cheap to rebuild: a few hundred passages."""

    def __init__(self, knowledge_dir: Path = KNOWLEDGE_DIR, course: Path | None = None):
        self.knowledge_dir = knowledge_dir
        self.course_dir = course or course_dir()
        self.errors: list[str] = []
        self.passages: list[Passage] = []
        for path in sorted(self.course_files()):
            try:
                self.passages.extend(_course_passages(path))
            except (documents.DocumentError, OSError, UnicodeDecodeError) as e:
                self.errors.append(f"{path.name}: {e}")
        if knowledge_dir.is_dir():
            for path in sorted(knowledge_dir.glob("*.md")):
                self.passages.extend(_markdown_passages(path, "summary"))
        self._by_key = {p.key: p for p in self.passages}
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._db.execute(
            "CREATE VIRTUAL TABLE passages USING fts5("
            "key UNINDEXED, title, section, text, tokenize = 'porter unicode61')"
        )
        self._db.executemany(
            "INSERT INTO passages VALUES (?, ?, ?, ?)",
            [(p.key, p.title, p.section, p.text) for p in self.passages],
        )
        self._lock = threading.Lock()

    def course_files(self) -> list[Path]:
        if not self.course_dir.is_dir():
            return []
        return [p for p in self.course_dir.iterdir() if p.suffix.lower().lstrip(".") in COURSE_TYPES]

    def search(self, query: str, limit: int = 5) -> list[Passage]:
        terms = _search_terms(query)
        if not terms:
            return []
        match = " OR ".join(f'"{t}"' for t in terms)
        with self._lock:
            rows = self._db.execute(
                "SELECT key, bm25(passages, 0.0, 4.0, 2.0, 1.0) AS score FROM passages "
                "WHERE passages MATCH ? ORDER BY score LIMIT ?",
                (match, limit * 4),
            ).fetchall()
        # bm25 scores are negative, and lower is better.
        ranked = sorted(
            rows,
            key=lambda row: row[1] * (COURSE_WEIGHT if self._by_key[row[0]].kind == "course" else 1.0),
        )
        return [self._by_key[key] for key, _ in ranked[:limit]]

    def get(self, key: str) -> Passage | None:
        return self._by_key.get(key)

    def entries(self) -> list[dict]:
        """One row per document, course material first."""
        seen: dict[tuple[str, str], dict] = {}
        for p in self.passages:
            entry = seen.setdefault((p.kind, p.title), {
                "title": p.title, "kind": p.kind, "source": p.source, "passages": 0, "sections": [],
            })
            entry["passages"] += 1
            if p.section not in entry["sections"] and not p.section.endswith("(continued)"):
                entry["sections"].append(p.section)
        return sorted(seen.values(), key=lambda e: (e["kind"] != "course", e["title"].lower()))


_cache: dict[tuple, Library] = {}
_cache_lock = threading.Lock()


def _signature(knowledge_dir: Path, course: Path) -> tuple:
    files = []
    for folder in (knowledge_dir, course):
        if folder.is_dir():
            files.extend((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in folder.iterdir() if p.is_file())
    return tuple(sorted(files))


def load_library(knowledge_dir: Path = KNOWLEDGE_DIR, course: Path | None = None) -> Library:
    """The library, rebuilt only when a file has been added, changed or removed."""
    course = course or course_dir()
    key = (str(knowledge_dir), str(course), _signature(knowledge_dir, course))
    with _cache_lock:
        if key not in _cache:
            _cache.clear()
            _cache[key] = Library(knowledge_dir, course)
        return _cache[key]


def _safe_name(name: str) -> str:
    base = PurePath(name).name  # Drops any folder part, including "..".
    base = re.sub(r"[^\w .&()+,-]", "_", base).strip(" .")
    if not base or PurePath(base).suffix.lower().lstrip(".") not in COURSE_TYPES:
        raise documents.DocumentError(f"{name} isn't a supported type. Use one of: {', '.join(COURSE_TYPES)}.")
    return base


MAX_COURSE_FILE_BYTES = 25_000_000
MAX_COURSE_PAGES = 500


def add_course_file(name: str, data: bytes, course: Path | None = None) -> int:
    """Saves an uploaded file to the course folder. Returns how many passages it adds."""
    course = course or course_dir()
    safe = _safe_name(name)
    if len(data) > MAX_COURSE_FILE_BYTES:
        raise documents.DocumentError(f"{safe} is larger than {MAX_COURSE_FILE_BYTES // 1_000_000} MB. Upload a smaller file.")
    if safe.lower().endswith(".pdf"):
        import io

        from pypdf import PdfReader

        try:
            pages = len(PdfReader(io.BytesIO(data)).pages)
        except Exception as e:  # noqa: BLE001 - reported below as an unreadable file
            raise documents.DocumentError(f"{safe} couldn't be read as a PDF: {e}") from e
        if pages > MAX_COURSE_PAGES:
            raise documents.DocumentError(f"{safe} has {pages} pages; the limit is {MAX_COURSE_PAGES}.")
    documents.read_document(safe, data)  # Rejects unreadable files before saving.
    course.mkdir(parents=True, exist_ok=True)
    path = course / safe
    path.write_bytes(data)
    try:
        return len(_course_passages(path))
    except Exception:
        path.unlink(missing_ok=True)
        raise


def remove_course_file(name: str, course: Path | None = None) -> None:
    course = course or course_dir()
    path = course / _safe_name(name)
    if path.parent.resolve() == course.resolve():
        path.unlink(missing_ok=True)
