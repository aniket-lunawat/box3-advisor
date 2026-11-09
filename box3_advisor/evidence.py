"""
Evidence IDs: one short ID for every piece of evidence the agent has seen.

Reports cite these IDs, so a claim can always be traced to the excerpt behind
it. The registry keeps the excerpt that was actually shown to Claude, which is
what the checker compares each claim against.

  W web and news     S SEC filing      A arXiv paper     O OpenAlex trend
  L built-in library summary          C course material
  U a file the user supplied with a request
  B the user's business profile, so facts about the business can be cited too
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Iterable

from .library import Passage
from .research import Signal

EXCERPT_CHARS = 1500
CITATION = re.compile(r"\b([WSAOLCUB])(\d{1,4})\b")

_SIGNAL_PREFIX = {"web": "W", "sec_edgar": "S", "arxiv": "A", "openalex": "O", "supplied": "U"}
PREFIX_LABELS = {
    "W": "web", "S": "SEC filing", "A": "arXiv paper", "O": "OpenAlex",
    "L": "built-in summary", "C": "course material", "U": "your file", "B": "business profile",
}


@dataclass
class EvidenceItem:
    id: str
    kind: str  # A label from PREFIX_LABELS
    title: str
    excerpt: str
    url: str = ""
    date: str = ""
    page: int | None = None
    source: str = ""  # Where it came from, for citing: a URL, file name or library key

    def line(self, excerpt_chars: int = EXCERPT_CHARS) -> str:
        """How the item is shown to Claude."""
        meta = ", ".join(x for x in (self.kind, self.date, f"page {self.page}" if self.page else "") if x)
        where = f"\n  {self.url}" if self.url else ""
        excerpt = self.excerpt if len(self.excerpt) <= excerpt_chars else self.excerpt[:excerpt_chars] + " [...]"
        return f"[{self.id}] {self.title} ({meta}){where}\n  {excerpt}"


def _prefix_for(signal: Signal) -> str:
    if signal.source == "document":  # A page the research agent opened.
        return "S" if "sec.gov" in signal.url else "W"
    return _SIGNAL_PREFIX.get(signal.source, "W")


@dataclass
class EvidenceRegistry:
    items: dict[str, EvidenceItem] = field(default_factory=dict)
    _counts: dict[str, int] = field(default_factory=dict)
    _keys: dict[tuple, str] = field(default_factory=dict)

    def _add(self, prefix: str, dedupe_key: tuple, **fields) -> str:
        if dedupe_key in self._keys:
            existing = self.items[self._keys[dedupe_key]]
            # An opened document replaces a search snippet with fuller text.
            if len(fields.get("excerpt", "")) > len(existing.excerpt):
                existing.excerpt = fields["excerpt"]
            return existing.id
        self._counts[prefix] = self._counts.get(prefix, 0) + 1
        item_id = f"{prefix}{self._counts[prefix]}"
        self.items[item_id] = EvidenceItem(id=item_id, kind=PREFIX_LABELS[prefix], **fields)
        self._keys[dedupe_key] = item_id
        return item_id

    def add_signal(self, signal: Signal) -> str:
        prefix = _prefix_for(signal)
        key = ("signal", prefix, signal.url or signal.title)
        return self._add(
            prefix, key, title=signal.title, excerpt=signal.snippet[:EXCERPT_CHARS],
            url=signal.url, date=signal.date, source=signal.url,
        )

    def add_signals(self, signals: Iterable[Signal]) -> list[str]:
        return [self.add_signal(s) for s in signals]

    def add_passage(self, passage: Passage) -> str:
        prefix = "C" if passage.kind == "course" else "L"
        return self._add(
            prefix, ("passage", passage.key), title=passage.label, excerpt=passage.text[:EXCERPT_CHARS],
            page=passage.page, source=passage.key,
        )

    def add_business(self, business) -> str:
        """The profile as one evidence item. Re-adding it refreshes the text."""
        from .business import VALUE_FIELDS

        names = ["industry", "what_it_does", "structure", "management_model", "objectives", "current_problem", *VALUE_FIELDS]
        lines = []
        for name in names:
            value = getattr(business, name)
            if value:
                shown = "; ".join(value) if isinstance(value, list) else value
                lines.append(f"{name.replace('_', ' ')} ({business.status(name)}): {shown}")
        text = "\n".join(lines)
        item_id = self._add("B", ("business", business.name), title=f"Business profile: {business.name}",
                            excerpt=text, source="business profile")
        self.items[item_id].excerpt = text
        return item_id

    def add_supplied(self, name: str, text: str) -> str:
        return self._add("U", ("supplied", name), title=name, excerpt=text[:EXCERPT_CHARS], source=name)

    def get(self, item_id: str) -> EvidenceItem | None:
        return self.items.get(item_id)

    def __len__(self) -> int:
        return len(self.items)

    def to_prompt(self, ids: Iterable[str] | None = None, excerpt_chars: int = EXCERPT_CHARS) -> str:
        chosen = [self.items[i] for i in ids if i in self.items] if ids is not None else list(self.items.values())
        return "\n\n".join(item.line(excerpt_chars) for item in chosen) or "(No evidence gathered yet.)"

    def invalid_citations(self, ids: Iterable[str]) -> list[str]:
        """Entries of a citations list that aren't an existing evidence ID, exactly."""
        bad = []
        for raw in ids:
            cited = str(raw).strip()
            if not (CITATION.fullmatch(cited) and cited in self.items) and cited not in bad:
                bad.append(cited)
        return bad

    def unknown_citations(self, texts: Iterable[str]) -> list[str]:
        """IDs cited in `texts` that don't exist, in the order first seen."""
        missing = []
        for text in texts:
            for prefix, number in CITATION.findall(text or ""):
                cited = f"{prefix}{number}"
                if cited not in self.items and cited not in missing:
                    missing.append(cited)
        return missing

    def to_dict(self) -> dict:
        return {
            "items": [asdict(i) for i in self.items.values()],
            "counts": dict(self._counts),
            "keys": [[list(key), item_id] for key, item_id in self._keys.items()],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "EvidenceRegistry":
        registry = cls()
        for raw in data.get("items", []):
            item = EvidenceItem(**raw)
            registry.items[item.id] = item
        registry._counts = dict(data.get("counts", {}))
        registry._keys = {tuple(key): item_id for key, item_id in data.get("keys", [])}
        return registry


def cited_ids(text: str) -> list[str]:
    return list(dict.fromkeys(f"{p}{n}" for p, n in CITATION.findall(text or "")))
