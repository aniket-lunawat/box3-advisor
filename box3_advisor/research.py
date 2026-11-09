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

import ipaddress
import os
import socket
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from html.parser import HTMLParser
from typing import Callable
from urllib.parse import urljoin, urlparse

import requests

SEC_LOOKBACK_YEARS = 3
ARXIV_PAUSE_SECONDS = 3.0  # arXiv asks for one request every 3 seconds
SEC_PAUSE_SECONDS = 0.2

# Phrases starting or ending on one of these aren't meaningful search terms.
_EDGE_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "by", "for", "from", "in", "into",
    "is", "of", "on", "or", "the", "to", "using", "with",
}


CONTACT_HOSTS = ("sec.gov", "export.arxiv.org", "arxiv.org", "openalex.org")


def user_agent(url: str = "") -> str:
    """
    SEC asks automated clients to identify themselves with contact details. Those are sent
    only to SEC and the research services, never to arbitrary pages the agent reads.
    """
    contact = os.environ.get("BOX3_CONTACT_EMAIL", "").strip()
    host = (urlparse(url).hostname or "") if url else ""
    allowed = not url or any(host == h or host.endswith("." + h) for h in CONTACT_HOSTS)
    return f"Box3Advisor/0.1 ({contact})" if contact and allowed else "Box3Advisor/0.1"


def safe_url(url: str) -> str:
    """Only http and https links are kept: anything else (javascript:, data:, file:) becomes empty."""
    url = (url or "").strip()
    return url if urlparse(url).scheme.lower() in ("http", "https") else ""


@dataclass
class Signal:
    source: str          # "web", "sec_edgar", "arxiv"
    title: str
    snippet: str
    url: str = ""
    date: str = ""
    matched_phrase: str = ""  # exact phrase that found this, where applicable
    matched_all_words: bool = False  # found by requiring every word, not a phrase


@dataclass
class ResearchBundle:
    query: str
    signals: list[Signal] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def add(self, signal: Signal) -> None:
        self.signals.append(signal)

    def add_error(self, source: str, message: str) -> None:
        self.errors.append(f"[{source}] {message}")


def _normalized_words(query: str) -> list[str]:
    return query.replace('"', " ").split()


def phrase_candidates(query: str, min_words: int = 3, limit: int = 8) -> list[str]:
    """
    Exact phrases to try for a query, longest first, starting with the whole
    query. Never narrower than `min_words`, because the point of searching on
    a phrase is to avoid matching documents on one or two common words.
    """
    words = _normalized_words(query)
    if not words:
        return []

    candidates: list[str] = []
    for size in range(len(words), min(min_words, len(words)) - 1, -1):
        for start in range(len(words) - size + 1):
            window = words[start:start + size]
            is_whole_query = size == len(words)
            if not is_whole_query and (
                window[0].lower() in _EDGE_STOPWORDS
                or window[-1].lower() in _EDGE_STOPWORDS
            ):
                continue
            candidates.append(" ".join(window))
    return candidates[:limit]


def _get(url: str, **kwargs) -> requests.Response:
    """GET with one retry on a server error (SEC search returns occasional 500s)."""
    resp = requests.get(url, **kwargs)
    if resp.status_code >= 500:
        time.sleep(2)
        resp = requests.get(url, **kwargs)
    resp.raise_for_status()
    return resp


def _first_phrase_with_results(
    query: str,
    fetch: Callable[[str], list[Signal]],
    pause: float,
) -> list[Signal]:
    """Try each candidate phrase in turn and return the first non-empty result."""
    for i, phrase in enumerate(phrase_candidates(query)):
        if i:
            time.sleep(pause)
        signals = fetch(phrase)
        if signals:
            for s in signals:
                s.matched_phrase = phrase
            return signals
    return []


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
                    url=safe_url(r.get("href", "")),
                )
            )
    return out


def sec_filing_url(hit: dict) -> str:
    """
    Link to the matched document. A search hit's `_id` is
    "<accession-with-dashes>:<filename>", and the archive path needs the
    company's CIK without leading zeros and the accession without dashes.
    """
    src = hit.get("_source", {})
    ciks = src.get("ciks") or []
    accession, _, filename = hit.get("_id", "").partition(":")
    accession = accession or src.get("adsh", "")
    if not ciks or not accession:
        return ""
    base = f"https://www.sec.gov/Archives/edgar/data/{int(ciks[0])}/{accession.replace('-', '')}"
    return f"{base}/{filename}" if filename else f"{base}/"


def _sec_hit_to_signal(hit: dict) -> Signal:
    src = hit.get("_source", {})
    names = src.get("display_names") or [""]
    root_forms = src.get("root_forms") or [""]
    form = src.get("form") or root_forms[0]
    filed = src.get("file_date", "")
    description = src.get("file_description", "")
    snippet = f"Form {form} filed {filed}"
    if description:
        snippet += f" ({description})"
    return Signal(
        source="sec_edgar",
        title=names[0],
        snippet=snippet,
        url=sec_filing_url(hit),
        date=filed,
    )


def search_sec_edgar(query: str, max_results: int = 5) -> list[Signal]:
    """
    SEC EDGAR full-text search — free, no key.
    Good for: what a public company is already saying about a technology
    or initiative in its own filings (10-K, 8-K, etc).

    Searches on exact phrases, since unquoted terms match almost anything.
    Only covers the last SEC_LOOKBACK_YEARS years.
    """
    today = date.today()
    start = today - timedelta(days=365 * SEC_LOOKBACK_YEARS)

    def fetch(phrase: str) -> list[Signal]:
        resp = _get(
            "https://efts.sec.gov/LATEST/search-index",
            params={
                "q": f'"{phrase}"',
                "forms": "10-K,8-K,10-Q",
                "dateRange": "custom",
                "startdt": start.isoformat(),
                "enddt": today.isoformat(),
            },
            headers={"User-Agent": user_agent()},
            timeout=20,
        )
        out: list[Signal] = []
        seen: set[str] = set()
        for hit in resp.json().get("hits", {}).get("hits", []):
            # One filing can match on several documents; list it once.
            accession = hit.get("_source", {}).get("adsh") or hit.get("_id", "")
            if accession in seen:
                continue
            seen.add(accession)
            out.append(_sec_hit_to_signal(hit))
            if len(out) == max_results:
                break
        return out

    return _first_phrase_with_results(query, fetch, SEC_PAUSE_SECONDS)


def search_arxiv(query: str, max_results: int = 5) -> list[Signal]:
    """arXiv API — free, no key. Good for how new/unproven a technology still is."""
    import xml.etree.ElementTree as ET

    ns = {"atom": "http://www.w3.org/2005/Atom"}

    def fetch_query(search_query: str) -> list[Signal]:
        resp = _get(
            "https://export.arxiv.org/api/query",
            params={
                "search_query": search_query,
                "start": 0,
                "max_results": max_results,
                "sortBy": "relevance",
                "sortOrder": "descending",
            },
            headers={"User-Agent": user_agent()},
            timeout=25,
        )
        root = ET.fromstring(resp.text)
        out: list[Signal] = []
        for entry in root.findall("atom:entry", ns):
            title = entry.findtext("atom:title", default="", namespaces=ns)
            summary = entry.findtext("atom:summary", default="", namespaces=ns)
            link = entry.findtext("atom:id", default="", namespaces=ns).strip()
            published = entry.findtext("atom:published", default="", namespaces=ns).strip()
            out.append(
                Signal(
                    source="arxiv",
                    title=" ".join(title.split()),
                    snippet=" ".join(summary.split())[:400],
                    url=link,
                    date=published[:10],
                )
            )
        return out

    signals = _first_phrase_with_results(
        query, lambda phrase: fetch_query(f'all:"{phrase}"'), ARXIV_PAUSE_SECONDS
    )
    if signals:
        return signals

    # Papers word things differently ("supply chain digital twin"), so as a last
    # resort require every meaningful word to appear, in any order.
    words = [w for w in _normalized_words(query) if w.lower() not in _EDGE_STOPWORDS]
    if len(words) < 2:
        return []
    time.sleep(ARXIV_PAUSE_SECONDS)
    signals = fetch_query(" AND ".join(f"all:{w}" for w in words))
    for s in signals:
        s.matched_all_words = True
    return signals


class _TextExtractor(HTMLParser):
    SKIPPED = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIPPED:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag in self.SKIPPED and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if not self._skip_depth and data.strip():
            self.parts.append(" ".join(data.split()))


def html_to_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    return "\n".join(extractor.parts)


READ_DEADLINE_SECONDS = 30
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _is_public(address: str) -> bool:
    """Public internet addresses only. IPv4 wrapped in IPv6 (mapped or NAT64) is unwrapped first."""
    ip = ipaddress.ip_address(address.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip in _NAT64:
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip.is_global


def _require_public_url(url: str) -> None:
    """Pages can steer an agent, so never let it reach this machine or its network."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only http and https web addresses can be opened.")
    for info in socket.getaddrinfo(parsed.hostname, parsed.port or 443):
        if not _is_public(info[4][0]):
            raise ValueError("That address points to a private or local network.")


def _require_public_peer(resp) -> None:
    """
    Checks the address actually connected to. The name is looked up again when connecting,
    so a DNS record that changes in between (DNS rebinding) could otherwise reach a local address.
    """
    conn = getattr(resp.raw, "_connection", None) or getattr(resp.raw, "connection", None)
    sock = getattr(conn, "sock", None)
    if sock is None:
        raise ValueError("Couldn't confirm which address the page came from, so it wasn't read.")
    if not _is_public(sock.getpeername()[0]):
        raise ValueError("That address points to a private or local network.")


def read_page(url: str, max_bytes: int = 3_000_000, max_redirects: int = 3) -> str:
    """Fetches a public web page or filing and returns its readable text."""
    session = requests.Session()
    session.trust_env = False  # A proxy from the environment would make the address checks meaningless
    deadline = time.monotonic() + READ_DEADLINE_SECONDS
    for _ in range(max_redirects + 1):
        _require_public_url(url)
        resp = session.get(
            url,
            headers={"User-Agent": user_agent(url)},
            timeout=20,
            stream=True,
            allow_redirects=False,  # each hop gets checked by the line above
        )
        with resp:
            _require_public_peer(resp)
            if resp.is_redirect:
                url = urljoin(url, resp.headers.get("Location", ""))
                continue
            if resp.status_code == 403 and urlparse(url).hostname.endswith("sec.gov"):
                raise ValueError(
                    "SEC refused the request. Reading filings needs BOX3_CONTACT_EMAIL set "
                    "to the user's contact details in .env."
                )
            resp.raise_for_status()
            content_type = resp.headers.get("Content-Type", "").lower()
            if not any(kind in content_type for kind in ("html", "text/plain", "xml")):
                raise ValueError(f"Can't read this type of document ({content_type or 'unknown'}).")
            body = b""
            for chunk in resp.iter_content(65536):
                body += chunk
                if len(body) >= max_bytes:
                    break
                if time.monotonic() > deadline:  # A server trickling bytes can't hold the agent for long
                    raise ValueError(f"The page took longer than {READ_DEADLINE_SECONDS} seconds to load.")
            text = body.decode(resp.encoding or "utf-8", errors="replace")
        return text.strip() if "text/plain" in content_type else html_to_text(text)
    raise ValueError("That page redirected too many times.")


def _describe_failure(error: Exception) -> str:
    if isinstance(error, requests.exceptions.SSLError):
        return (
            "HTTPS certificate could not be verified. This usually means "
            "antivirus or a proxy on this network is re-signing traffic, not "
            "that the source is down. Install the requirements (they include "
            "`truststore`), or set REQUESTS_CA_BUNDLE to that product's root "
            f"certificate. Original error: {error}"
        )
    return str(error)


def _run_phrase_source(
    bundle: ResearchBundle,
    source: str,
    label: str,
    search: Callable[[str], list[Signal]],
    coverage: str = "",
) -> None:
    """Run a phrase-based source and record what it matched, or that it didn't."""
    try:
        signals = search(bundle.query)
    except Exception as e:  # noqa: BLE001 - surface any backend failure, keep going
        bundle.add_error(source, _describe_failure(e))
        return

    bundle.signals.extend(signals)
    suffix = f" ({coverage})" if coverage else ""
    full_query = " ".join(_normalized_words(bundle.query)).lower()
    if not signals:
        bundle.notes.append(
            f"{label}: no matches for the query or the phrases within it{suffix}. "
            "That isn't evidence the topic is absent from this source."
        )
    elif signals[0].matched_all_words:
        bundle.notes.append(
            f"{label}: no phrase match, so these results contain all the query's "
            f"words in any order and may be less on-topic{suffix}."
        )
    elif signals[0].matched_phrase.lower() != full_query:
        bundle.notes.append(
            f"{label}: no match for the full query, so these results match the "
            f'narrower phrase "{signals[0].matched_phrase}"{suffix}.'
        )
    else:
        bundle.notes.append(f"{label}: results match the full query{suffix}.")


def gather(query: str, include_sec: bool = True, include_arxiv: bool = True,
           pause_between_calls: float = 1.0) -> ResearchBundle:
    """Run all free-source searches for a query and collect results + errors."""
    bundle = ResearchBundle(query=query)

    try:
        web_signals = search_web(query)
        bundle.signals.extend(web_signals)
        if not web_signals:
            bundle.notes.append("Web search: no results.")
    except Exception as e:  # noqa: BLE001 - surface any backend failure, keep going
        bundle.add_error("web", _describe_failure(e))

    if include_sec:
        time.sleep(pause_between_calls)
        _run_phrase_source(
            bundle, "sec_edgar", "SEC EDGAR", search_sec_edgar,
            coverage=f"filings from the last {SEC_LOOKBACK_YEARS} years",
        )

    if include_arxiv:
        time.sleep(pause_between_calls)
        _run_phrase_source(bundle, "arxiv", "arXiv", search_arxiv)

    return bundle


OPENALEX_URL = "https://api.openalex.org/works"
TREND_YEARS = 10
MIN_PHRASE_PAPERS = 20


def search_openalex_trend(topic: str, years: int = TREND_YEARS, today: date | None = None) -> tuple[dict[int, int], Signal]:
    """
    Research papers per year matching `topic`, from OpenAlex (free, no key).
    Shows where a technology sits on its S-curve. The current year is partial,
    and the signal says so.
    """
    topic = topic.strip()
    if not topic:
        raise ValueError("The topic was empty.")
    this_year = (today or date.today()).year
    first = this_year - years + 1

    def fetch(search: str) -> dict[int, int]:
        resp = _get(
            OPENALEX_URL,
            params={"search": search, "filter": f"from_publication_date:{first}-01-01", "group_by": "publication_year"},
            headers={"User-Agent": user_agent()},
            timeout=20,
        )
        found = {year: 0 for year in range(first, this_year + 1)}
        for group in resp.json().get("group_by", []):
            try:
                year = int(group.get("key"))
            except (TypeError, ValueError):
                continue
            if first <= year <= this_year:
                found[year] = int(group.get("count", 0))
        return found

    # The exact phrase first: loose words match far too much ("large quantitative models"
    # matched hundreds of thousands of unrelated papers a year).
    matched = "exact phrase"
    counts = fetch(f'"{topic}"') if " " in topic else fetch(topic)
    if " " in topic and sum(counts.values()) < MIN_PHRASE_PAPERS:
        counts, matched = fetch(topic), "all the words, as the exact phrase found too few"
    shown = "; ".join(f"{y}: {n:,}" for y, n in counts.items())
    signal = Signal(
        source="openalex",
        title=f'Research papers per year on "{topic}" (OpenAlex)',
        snippet=f"Papers per year matching {matched}: {shown}. {this_year} is only partly counted so far.",
        url=f"https://openalex.org/works?search={requests.utils.quote(topic)}",
        date=(today or date.today()).isoformat(),
    )
    return counts, signal
