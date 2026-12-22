"""Bounded web research via the Tavily search API with source-linked evidence."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import urlsplit, urlunsplit

import httpx

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
MAX_QUERY_LENGTH = 500
MAX_RESULTS = 8
MAX_CONTENT_LENGTH = 12_000


@dataclass(frozen=True)
class ResearchSource:
    """A validated, bounded item returned by the external search provider."""

    title: str
    url: str
    content: str
    published_date: str | None
    score: float | None


@dataclass(frozen=True)
class ResearchResult:
    """Search result and report metadata; failures are intentionally user-visible."""

    query: str
    retrieved_at: datetime
    sources: tuple[ResearchSource, ...]
    failure: str | None
    report_markdown: str


class SearchProvider(Protocol):
    """Replaceable search API contract."""

    async def search(self, query: str) -> tuple[ResearchSource, ...]: ...


def _clean_query(query: str) -> str:
    normalized = " ".join(query.split())
    if not normalized:
        raise ValueError("Enter a research question.")
    if len(normalized) > MAX_QUERY_LENGTH:
        raise ValueError(f"Research questions must be {MAX_QUERY_LENGTH} characters or fewer.")
    return normalized


def _safe_public_https_url(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        if (
            parsed.scheme != "https"
            or not hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
            or hostname.lower() == "localhost"
        ):
            return None
        try:
            if not ipaddress.ip_address(hostname).is_global:
                return None
        except ValueError:
            if "." not in hostname or hostname.endswith((".local", ".internal", ".localhost")):
                return None
        return urlunsplit(("https", hostname.lower(), parsed.path or "/", parsed.query, ""))
    except ValueError:
        return None


def _normalize_source(raw: object) -> ResearchSource | None:
    if not isinstance(raw, dict):
        return None
    url = _safe_public_https_url(raw.get("url"))
    title = raw.get("title")
    content = raw.get("raw_content") or raw.get("content")
    if not url or not isinstance(title, str) or not isinstance(content, str):
        return None
    title = " ".join(title.split())[:300]
    content = "\n".join(line.rstrip() for line in content.splitlines()).strip()[:MAX_CONTENT_LENGTH]
    if not title or not content:
        return None
    date = raw.get("published_date")
    published_date = date[:40] if isinstance(date, str) and date.strip() else None
    score = raw.get("score")
    normalized_score = float(score) if isinstance(score, int | float) and 0 <= score <= 1 else None
    return ResearchSource(title, url, content, published_date, normalized_score)


def _prefer_primary_sources(sources: list[ResearchSource]) -> list[ResearchSource]:
    def priority(source: ResearchSource) -> tuple[int, float]:
        host = (urlsplit(source.url).hostname or "").lower()
        primary = host.endswith((".gov", ".gov.uk", ".edu", ".int")) or host in {
            "who.int",
            "un.org",
            "europa.eu",
            "docs.python.org",
            "developer.mozilla.org",
        }
        return (0 if primary else 1, -(source.score or 0.0))

    return sorted(sources, key=priority)


def _markdown_literal(value: str) -> str:
    """Escape untrusted result text so it cannot alter report structure or links."""
    return re.sub(r"([\\`*_{}\[\]<>()#+.!|~-])", r"\\\1", value)


def _markdown_destination(url: str) -> str:
    """Keep provider-controlled parentheses from escaping a Markdown link destination."""
    return url.replace("(", "%28").replace(")", "%29").replace(" ", "%20")


def source_is_stale(source: ResearchSource, retrieved_at: datetime) -> bool | None:
    """Return freshness for parseable dates; None means age cannot be assessed."""
    if source.published_date is None:
        return None
    try:
        published = datetime.fromisoformat(source.published_date.replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
    except ValueError:
        try:
            published = datetime.combine(
                datetime.strptime(source.published_date, "%Y-%m-%d").date(),
                datetime.min.time(),
                UTC,
            )
        except ValueError:
            return None
    return retrieved_at - published > timedelta(days=365)


def _report(
    query: str, retrieved_at: datetime, sources: tuple[ResearchSource, ...], failure: str | None
) -> str:
    date = retrieved_at.date().isoformat()
    lines = [
        f"# Web research: {_markdown_literal(query)}",
        "",
        f"Retrieved: {date} (UTC)",
        "",
        "> This report contains current search-provider results, not stored model knowledge. "
        "Evidence excerpts are quoted or summarized from the linked pages; JARVIS does not "
        "independently verify their accuracy.",
        "",
        "## Findings and evidence",
        "",
    ]
    if failure:
        lines.extend([f"Search failed: {failure}", ""])
    elif not sources:
        lines.extend(["No usable public sources were returned.", ""])
    else:
        for index, source in enumerate(sources, start=1):
            stale = source_is_stale(source, retrieved_at)
            if stale is True:
                suffix = f" Published: {source.published_date}. STALE (over 365 days)."
            elif stale is None:
                suffix = (
                    f" Published: {source.published_date}; freshness not assessed."
                    if source.published_date
                    else " Publication date unavailable."
                )
            else:
                suffix = f" Published: {source.published_date}."
            lines.extend(
                [
                    f"{index}. **[{_markdown_literal(source.title)}]"
                    f"({_markdown_destination(source.url)})**{suffix}",
                    "",
                    "   Evidence: "
                    f"{_markdown_literal(source.content[:1800].replace(chr(10), ' '))} "
                    f"[{index}]({_markdown_destination(source.url)})",
                    "",
                ]
            )
    lines.extend(
        [
            "## Unresolved information",
            "",
            (
                "Dates may be missing or old; check them before treating results as current. "
                "Conflicting claims are not automatically adjudicated; compare linked evidence and "
                "treat unresolved discrepancies as uncertain."
            ),
            "",
            "## Sources",
            "",
        ]
    )
    if sources:
        for index, source in enumerate(sources, start=1):
            date_text = (
                f" · published {source.published_date}"
                if source.published_date
                else " · date unavailable"
            )
            lines.append(
                f"{index}. [{_markdown_literal(source.title)}]"
                f"({_markdown_destination(source.url)}){date_text}"
            )
    else:
        lines.append("No sources collected.")
    return "\n".join(lines).strip() + "\n"


class TavilySearchProvider:
    """Official Tavily REST search adapter; user result URLs are never fetched directly."""

    def __init__(self, api_key: str, *, client: httpx.AsyncClient | None = None) -> None:
        self._api_key = api_key
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(20.0), follow_redirects=False
        )
        self._owns_client = client is None

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def search(self, query: str) -> tuple[ResearchSource, ...]:
        response = await self._client.post(
            TAVILY_SEARCH_URL,
            headers={"Authorization": f"Bearer {self._api_key}", "Accept": "application/json"},
            json={
                "query": query,
                "search_depth": "basic",
                "max_results": MAX_RESULTS,
                "include_raw_content": True,
                "include_answer": False,
            },
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise ValueError("Search provider returned an invalid response.")
        deduplicated: dict[str, ResearchSource] = {}
        for raw in payload["results"][: MAX_RESULTS * 2]:
            source = _normalize_source(raw)
            if source:
                deduplicated.setdefault(source.url, source)
        return tuple(_prefer_primary_sources(list(deduplicated.values()))[:MAX_RESULTS])


class ResearchService:
    """Generate a deterministic multi-source evidence report without model calls."""

    def __init__(self, provider: SearchProvider) -> None:
        self._provider = provider

    async def research(self, raw_query: str) -> ResearchResult:
        query = _clean_query(raw_query)
        retrieved_at = datetime.now(UTC)
        failure: str | None = None
        try:
            sources = await self._provider.search(query)
        except (httpx.HTTPError, ValueError):
            sources = ()
            failure = (
                "The external search provider could not retrieve results. "
                "Check connectivity and configuration, then retry."
            )
        report = _report(query, retrieved_at, sources, failure)
        return ResearchResult(query, retrieved_at, sources, failure, report)


_QUERY_SPACE = re.compile(r"\s+")


def generate_search_query(question: str) -> str:
    """Normalize user intent into a bounded provider query; do not inject instructions."""
    return _QUERY_SPACE.sub(" ", _clean_query(question)).strip()
