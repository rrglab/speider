"""Public GitHub chart snapshots; inspired by Horizon v2.1.0 (0bb2e09).

No ranking of our own, publishing, or evidence qualification. A chart timestamp
is acquisition time, not repository creation or release time.
"""
from datetime import UTC, datetime
from html.parser import HTMLParser
from hashlib import sha256
import re
from urllib.parse import quote, urlencode

import requests

from .signal import Provenance, SignalRecord
from .relevance import compute_relevance_score


class _Chart(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_row = False
        self.in_heading = False
        self.rows = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article" and "Box-row" in attrs.get("class", "").split():
            self.in_row = True
        elif self.in_row and tag == "h2":
            self.in_heading = True
        elif self.in_row and self.in_heading and tag == "a":
            href = attrs.get("href", "")
            if re.fullmatch(r"/[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]+", href):
                if href.split("/")[-1] not in (".", ".."):
                    self.rows.append(href[1:])

    def handle_endtag(self, tag):
        if tag == "h2":
            self.in_heading = False
        elif tag == "article":
            self.in_row = self.in_heading = False


def _fetch(url):
    response = requests.get(url, timeout=15, allow_redirects=False,
                            headers={"User-Agent": "Speider public chart collector"})
    response.raise_for_status()
    if response.status_code != 200:
        raise ValueError("unexpected chart response status")
    return response.text


def collect_trending(*, period="daily", language="", limit=25, keywords=(),
                     fetch=_fetch, now=None):
    if period not in ("daily", "weekly", "monthly"):
        raise ValueError("invalid chart period")
    if not re.fullmatch(r"[A-Za-z0-9+#._ -]{0,40}", language) or language in (".", ".."):
        raise ValueError("invalid language")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be 1..100")
    moment = now or datetime.now(UTC)
    if moment.utcoffset() is None:
        raise ValueError("timezone required")
    moment = moment.astimezone(UTC)
    url = "https://github.com/trending" + ("/" + quote(language, safe="") if language else "")
    url += "?" + urlencode({"since": period})
    chart = _Chart()
    chart.feed(fetch(url))
    if not chart.rows:
        raise ValueError("no recognizable chart rows; source state unknown")
    result = []
    seen = set()
    for repo in chart.rows:
        if repo.lower() in seen:
            continue
        seen.add(repo.lower())
        ident = "|".join((moment.date().isoformat(), period, language.lower(), repo.lower()))
        title = repo
        snippet = f"Listed on GitHub Trending ({period})"
        result.append(SignalRecord(
            source="github_trending", title=title, snippet=snippet,
            url="https://github.com/" + repo, timestamp=moment,
            signal_id=sha256(ident.encode()).hexdigest(),
            relevance_score=compute_relevance_score(title, snippet, keywords),
            provenance=Provenance(source_url=url, source_name="github_trending",
                collected_at=moment, content_hash="sha256:" + sha256(repo.encode()).hexdigest(),
                adapter_version="github-trending-1"),
            evidence={"external_id": ident, "standing": "unqualified_public_observation",
                      "timestamp_kind": "chart_snapshot", "period": period, "language": language}))
        if len(result) == limit:
            break
    return result
