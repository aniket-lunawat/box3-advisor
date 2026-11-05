"""
Free-source research gathering for Box 3 Advisor.

Pulls weak-signal material from sources that don't require a paid
subscription or API key:
  - DuckDuckGo web search (news, general coverage, product pages)
  - SEC EDGAR full-text search (public company filings)
  - arXiv (recent research papers)

Gartner / MIT Technology Review are paywalled and are NOT fetched here.
If the user has NYU-library access to those, they should be pasted in
separately (see build_dossier's `supplied_material` argument) rather
than scraped.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import requests

USER_AGENT = "Box3Advisor/0.1 (research tool; contact: set via config)"


@dataclass
class Signal:
    source: str          # "web", "sec_edgar", "arxiv"
    title: str
    snippet: str
    url: str = ""
    date: str = ""


@dataclass
class ResearchBundle:
    query: str
    signals: list[Signal] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def add(self, signal: Signal) -> None:
        self.signals.append(signal)

    def add_error(self, source: str, message: str) -> None:
        self.errors.append(f"[{source}] {message}")


def search_web(query: str, max_results: int = 8) -> list[Signal]:
    """General web/news search via DuckDuckGo (no API key required)."""
    from ddgs import DDGS

    out: list[Signal] = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=max_results):
            out.append(
                Signal(
                    source="web",
                    title=r.get("title", ""),
                    snippet=r.get("body", ""),
                    url=r.get("href", ""),
                )
            )
    return out


def search_sec_edgar(query: str, max_results: int = 5) -> list[Signal]:
    """
    SEC EDGAR full-text search — free, no key.
    Good for: what a public company is already saying about a technology
    or initiative in its own filings (10-K, 8-K, etc).
    Docs: https://efts.sec.gov/LATEST/search-index?q=...
    """
    url = "https://efts.sec.gov/LATEST/search-index"
    params = {"q": query, "forms": "10-K,8-K,10-Q", "dateRange": "custom"}
    headers = {"User-Agent": USER_AGENT}
    resp = requests.get(url, params=params, headers=headers, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    out: list[Signal] = []
    for hit in data.get("hits", {}).get("hits", [])[:max_results]:
        src = hit.get("_source", {})
        out.append(
            Signal(
                source="sec_edgar",
                title=src.get("display_names", [""])[0],
                snippet=f"Form {src.get('root_form', '')} filed {src.get('file_date', '')}",
                url=f"https://www.sec.gov/Archives/edgar/data/{hit.get('_id', '')}",
                date=src.get("file_date", ""),
            )
        )
    return out


def search_arxiv(query: str, max_results: int = 5) -> list[Signal]:
    """arXiv API — free, no key. Good for how new/unproven a technology still is."""
    import xml.etree.ElementTree as ET

    url = "http://export.arxiv.org/api/query"
    params = {
        "search_query": f"all:{query}",
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(resp.text)

    out: list[Signal] = []
    for entry in root.findall("atom:entry", ns):
        title = entry.findtext("atom:title", default="", namespaces=ns).strip()
        summary = entry.findtext("atom:summary", default="", namespaces=ns).strip()
        link = entry.findtext("atom:id", default="", namespaces=ns).strip()
        published = entry.findtext("atom:published", default="", namespaces=ns).strip()
        out.append(
            Signal(
                source="arxiv",
                title=title,
                snippet=summary[:400],
                url=link,
                date=published[:10],
            )
        )
    return out


def gather(query: str, include_sec: bool = True, include_arxiv: bool = True,
           pause_between_calls: float = 1.0) -> ResearchBundle:
    """Run all free-source searches for a query and collect results + errors."""
    bundle = ResearchBundle(query=query)

    try:
        bundle.signals.extend(search_web(query))
    except Exception as e:  # noqa: BLE001 - surface any backend failure, keep going
        bundle.add_error("web", str(e))

    if include_sec:
        time.sleep(pause_between_calls)
        try:
            bundle.signals.extend(search_sec_edgar(query))
        except Exception as e:  # noqa: BLE001
            bundle.add_error("sec_edgar", str(e))

    if include_arxiv:
        time.sleep(pause_between_calls)
        try:
            bundle.signals.extend(search_arxiv(query))
        except Exception as e:  # noqa: BLE001
            bundle.add_error("arxiv", str(e))

    return bundle
