"""Pluggable source adapters for the Speider field collector.

Each adapter implements BaseAdapter and produces a list of SignalRecords.
Start with three real adapters:
  1. RSSNewsAdapter — generic RSS/Atom feed fetcher.
  2. TEDTenderAdapter — TED EU public procurement RSS feed.
  3. HTTPJsonAdapter — generic HTTP/JSON API polling.

Adding a new adapter: subclass BaseAdapter, implement collect(), register in
config/sources.yaml.

Public sources only. No authenticated scraping of private data.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import Any

import requests

from speider.relevance import compute_relevance_score, passes_threshold
from speider.signal import Provenance, SignalRecord

# ---------------------------------------------------------------------------
# Adapter config helpers
# ---------------------------------------------------------------------------

def _env_or_default(key: str, default: str) -> str:
    return os.environ.get(key, default)


def _strip_html(text: str) -> str:
    """Crude HTML tag stripping for snippet extraction."""
    return re.sub(r"<[^>]+>", "", text).strip()


def _content_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Base adapter
# ---------------------------------------------------------------------------

class BaseAdapter(ABC):
    """Abstract base for all Speider source adapters.

    Subclasses must override:
      - collect() -> list[SignalRecord]

    Optional override:
      - name: str  (canonical source identifier, used in SignalRecord.source)
    """

    name: str = "base"

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self._keywords: list[str] = self.config.get("keywords", [])
        self._threshold: float = max(
            0.0,
            min(
                1.0,
                self.config.get(
                    "relevance_threshold",
                    float(os.environ.get("SPEIDER_RELEVANCE_THRESHOLD", "0.3")),
                ),
            ),
        )

    @abstractmethod
    def collect(self) -> list[SignalRecord]:
        """Fetch and return all signals from this source."""
        ...

    def _filter_signals(self, records: list[SignalRecord]) -> list[SignalRecord]:
        """Apply keyword relevance filter, tagging each record with its score.
        Only records passing the threshold are returned.
        """
        filtered: list[SignalRecord] = []
        for rec in records:
            score = compute_relevance_score(rec.title, rec.snippet, self._keywords)
            rec.relevance_score = score
            if passes_threshold(score, self._threshold):
                filtered.append(rec)
        return filtered

    def _make_provenance(
        self,
        source_url: str | None = None,
        content: str | None = None,
    ) -> Provenance:
        return Provenance(
            source_url=source_url,
            source_name=self.name,
            collected_at=datetime.now(UTC),
            content_hash=_content_hash(content or ""),
            adapter_version=self.config.get("adapter_version", "0.1.0"),
        )

    def _parse_rfc822(self, date_str: str | None) -> datetime:
        """Try to parse various RSS date formats, fall back to now."""
        if not date_str:
            return datetime.now(UTC)
        # Try common RSS date formats
        for fmt in (
            "%a, %d %b %Y %H:%M:%S %z",
            "%a, %d %b %Y %H:%M:%S %Z",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d",
        ):
            try:
                parsed = datetime.strptime(date_str.strip(), fmt)  # noqa: DTZ007
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=UTC)
                return parsed
            except ValueError:
                continue
        return datetime.now(UTC)

    def _get_with_retry(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        max_retries: int = 3,
        backoff_base: float = 2.0,
    ) -> requests.Response | None:
        """GET with exponential backoff on transient failures.

        Retries on connection errors, timeouts, HTTP 429 (rate limited),
        500/502/503/504. Returns the successful Response, or ``None`` after
        exhausting retries. Never raises — adapter callers treat ``None`` as
        a degraded source (graceful degradation).
        """
        headers = headers or {}
        for attempt in range(max_retries):
            try:
                resp = requests.get(
                    url, params=params, headers=headers, timeout=30
                )
            except (
                requests.RequestException,
                requests.exceptions.Timeout,
            ):
                # Connection/timeout error: fall through to backoff + retry.
                pass
            else:
                if resp.status_code == 200:
                    return resp
                # Retryable server/rate-limit errors only.
                if resp.status_code in (429, 500, 502, 503, 504):
                    pass
                else:
                    # Non-retryable (4xx auth/config). Surface nothing.
                    return None
            # Back off before the next attempt.
            if attempt < max_retries - 1:
                time.sleep(backoff_base ** attempt)
        # Exhausted retries — caller treats None as a degraded source.
        return None


# ---------------------------------------------------------------------------
# RSS News Adapter
# ---------------------------------------------------------------------------

class RSSNewsAdapter(BaseAdapter):
    """Generic RSS/Atom feed collector.

    Config (from sources.yaml):
      feed_url: URL of the RSS/Atom feed.
      keywords: list of relevance keywords.
    """

    name: str = "rss_news"

    def collect(self) -> list[SignalRecord]:
        feed_url = self.config.get("feed_url", "")
        if not feed_url:
            return []

        headers = {
            "User-Agent": (
                "Speider/0.1.0 (VALO field collector; "
                "https://github.com/rrglab/speider)"
            ),
        }

        try:
            resp = requests.get(feed_url, headers=headers, timeout=30)
            resp.raise_for_status()
        except requests.RequestException:
            return []

        return self._filter_signals(self._parse_feed(resp.text, feed_url))

    def _parse_feed(self, xml_text: str, feed_url: str) -> list[SignalRecord]:
        records: list[SignalRecord] = []
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return []

        # Look for channel > item (RSS) or feed > entry (Atom)
        items: list[ET.Element] = []

        # Try RSS 2.0: rss/channel/item
        channel = root.find("channel")
        if channel is not None:
            items = channel.findall("item")
        else:
            # Try Atom: feed/entry
            items = root.findall("{http://www.w3.org/2005/Atom}entry")
            if not items:
                # Try without namespace (some feeds)
                items = root.findall("entry")

        for item in items:
            title = ""
            link = ""
            description = ""
            pub_date = None

            # RSS fields
            title_el = item.find("title")
            if title_el is not None:
                title = title_el.text or ""

            link_el = item.find("link")
            if link_el is not None:
                link = link_el.text or ""
                # Atom uses <link href="..." />
                if not link:
                    link = link_el.get("href", "")

            desc_el = item.find("description")
            if desc_el is not None:
                description = _strip_html(desc_el.text or "")

            pub_date_el = item.find("pubDate")
            if pub_date_el is not None:
                pub_date = pub_date_el.text

            # Atom-specific fields (if RSS parsing didn't find them)
            if not title:
                title_el = item.find("{http://www.w3.org/2005/Atom}title")
                if title_el is not None:
                    title = title_el.text or ""
            if not link:
                link_el = item.find("{http://www.w3.org/2005/Atom}link")
                if link_el is not None:
                    link = link_el.get("href", "")
            if not pub_date:
                updated_el = item.find("{http://www.w3.org/2005/Atom}updated")
                if updated_el is not None:
                    pub_date = updated_el.text

            snippet = (description or title)[:500]
            ts = self._parse_rfc822(pub_date)

            records.append(
                SignalRecord(
                    source=self.name,
                    title=title,
                    snippet=snippet,
                    url=link or None,
                    timestamp=ts,
                    provenance=self._make_provenance(
                        source_url=feed_url, content=title + snippet
                    ),
                )
            )

        return records


# ---------------------------------------------------------------------------
# TED Tender Adapter
# ---------------------------------------------------------------------------

class TEDTenderAdapter(BaseAdapter):
    """TED (Tenders Electronic Daily) EU public procurement feed.

    Fetches the TED SIMAP RSS feed for a business sector and filters by
    CPV codes / keywords defined in the source config.

    The legacy ``/api/notices?format=rss`` endpoint was retired; TED now
    exposes per-sector RSS feeds at:
        https://ted.europa.eu/en/simap/rss-feed/-/rss/search/{sector}
    where ``sector`` is a SIMAP business-sector code (e.g. ``ener``=Energy,
    ``comp``=Computer & related, ``core``=Construction, ``teeq``=Technology).

    Source: https://ted.europa.eu/
    RSS:    https://ted.europa.eu/en/simap/rss-feed
    """

    name: str = "ted_tenders"

    _BASE = "https://ted.europa.eu/en/simap/rss-feed/-/rss/search"

    def _feed_url(self) -> str:
        if self.config.get("feed_url"):
            return str(self.config["feed_url"])
        sector = str(self.config.get("sector", "ener")).strip()
        return f"{self._BASE}/{sector}"

    def collect(self) -> list[SignalRecord]:
        feed_url = self._feed_url()

        headers = {
            "User-Agent": (
                "Speider/0.1.0 (VALO field collector; "
                "https://github.com/rrglab/speider)"
            ),
        }

        try:
            resp = requests.get(feed_url, headers=headers, timeout=30)
            resp.raise_for_status()
        except requests.RequestException:
            return []

        return self._filter_signals(self._parse_feed(resp.text, feed_url))

    def _parse_feed(self, xml_text: str, feed_url: str) -> list[SignalRecord]:
        records: list[SignalRecord] = []
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return []

        items: list[ET.Element] = []

        # Try RSS 2.0
        channel = root.find("channel")
        if channel is not None:
            items = channel.findall("item")

        for item in items:
            title = ""
            link = ""
            description = ""
            pub_date = None

            title_el = item.find("title")
            if title_el is not None:
                title = title_el.text or ""

            link_el = item.find("link")
            if link_el is not None:
                link = link_el.text or ""

            desc_el = item.find("description")
            if desc_el is not None:
                description = _strip_html(desc_el.text or "")

            pub_date_el = item.find("pubDate")
            if pub_date_el is not None:
                pub_date = pub_date_el.text

            snippet = (description or title)[:500]
            ts = self._parse_rfc822(pub_date)

            records.append(
                SignalRecord(
                    source=self.name,
                    title=title,
                    snippet=snippet,
                    url=link or None,
                    timestamp=ts,
                    provenance=self._make_provenance(
                        source_url=feed_url, content=title + snippet
                    ),
                    raw={
                        "cpv_codes": self.config.get("cpv_codes", []),
                    },
                )
            )

        return records


# ---------------------------------------------------------------------------
# Generic HTTP/JSON Adapter
# ---------------------------------------------------------------------------

class HTTPJsonAdapter(BaseAdapter):
    """Generic HTTP/JSON API polling adapter.

    Fetches a JSON endpoint, extracts records from a configurable JSON path,
    and emits SignalRecords. Designed for public APIs that return JSON arrays
    or objects with a list field.

    Config:
      url: API endpoint URL.
      headers: dict of extra HTTP headers.
      json_path: dot-separated path to the array in JSON response
                 (e.g. "data.items" or "results").
      title_field: field name for the title (default "title").
      url_field: field name for the permalink (default "url").
      snippet_field: field name for the snippet (default "snippet" or "description").
      keywords: relevance keywords.
    """

    name: str = "http_json"

    def collect(self) -> list[SignalRecord]:
        url = self.config.get("url", "")
        if not url:
            return []

        extra_headers: dict[str, str] = self.config.get("headers", {})
        headers = {
            "User-Agent": (
                "Speider/0.1.0 (VALO field collector; "
                "https://github.com/rrglab/speider)"
            ),
            "Accept": "application/json",
            **extra_headers,
        }

        try:
            resp = requests.get(url, headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError):
            return []

        items = self._resolve_json_path(data, self.config.get("json_path", ""))
        if not isinstance(items, list):
            return []

        title_field = self.config.get("title_field", "title")
        url_field = self.config.get("url_field", "url")
        snippet_field = self.config.get("snippet_field", "snippet")

        raw_records: list[SignalRecord] = []
        for item in items:
            if not isinstance(item, dict):
                continue

            title = str(item.get(title_field, "") or "")
            link = str(item.get(url_field, "") or "")
            snippet = str(
                item.get(snippet_field, item.get("description", "")) or ""
            )[:500]
            ts_str = item.get("timestamp") or item.get("date") or item.get("published_at")

            ts = self._parse_rfc822(str(ts_str) if ts_str else None)

            raw_records.append(
                SignalRecord(
                    source=self.name,
                    title=title,
                    snippet=snippet,
                    url=link or None,
                    timestamp=ts,
                    provenance=self._make_provenance(
                        source_url=url, content=title + snippet
                    ),
                    raw={"endpoint_url": url},
                )
            )

        return self._filter_signals(raw_records)

    @staticmethod
    def _resolve_json_path(data: Any, path: str) -> Any:
        """Resolve a dot-separated path in a nested JSON structure."""
        if not path:
            return data if isinstance(data, list) else []
        parts = path.split(".")
        current = data
        for part in parts:
            if isinstance(current, dict):
                current = current.get(part, {})
            elif isinstance(current, list):
                try:
                    idx = int(part)
                    current = current[idx]
                except (ValueError, IndexError):
                    return []
            else:
                return []
        return current if isinstance(current, list) else [current] if current else []


# ---------------------------------------------------------------------------
# GitHub Releases Adapter
# ---------------------------------------------------------------------------

