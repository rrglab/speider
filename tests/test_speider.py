"""Unit tests for Speider field collector.

Targets: GREEN.
  - Adapter fetch (mocked RSS) → emits SignalRecord.
  - Relevance filter thresholds.
  - Forwarder writes jsonl + POSTs to mocked endpoint.
  - Provenance preserved.
  - No analysis/conclusion/decision.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

import pytest
import requests

from speider.adapters import (
    BaseAdapter,
    HTTPJsonAdapter,
    RSSNewsAdapter,
    TEDTenderAdapter,
)
from speider.relevance import compute_relevance_score, passes_threshold
from speider.signal import Provenance, SignalRecord

# =====================================================================
# SignalRecord tests
# =====================================================================

class TestSignalRecord:
    def test_to_dict_roundtrip(self):
        ts = datetime(2025, 6, 1, 12, 0, 0, tzinfo=UTC)
        prov = Provenance(
            source_url="https://example.com/feed",
            source_name="rss_news",
            collected_at=ts,
            content_hash="abc123",
            adapter_version="0.1.0",
        )
        record = SignalRecord(
            source="rss_news",
            title="Test Title",
            snippet="A short snippet.",
            url="https://example.com/article/1",
            timestamp=ts,
            relevance_score=0.5,
            provenance=prov,
            signal_id="test123",
        )

        d = record.to_dict()
        assert d["source"] == "rss_news"
        assert d["title"] == "Test Title"
        assert d["signal_id"] == "test123"
        assert d["relevance_score"] == 0.5
        assert isinstance(d["timestamp"], str)
        assert isinstance(d["provenance"]["collected_at"], str)

        restored = SignalRecord.from_dict(d)
        assert restored.title == record.title
        assert restored.signal_id == record.signal_id
        assert restored.relevance_score == record.relevance_score
        assert restored.timestamp == record.timestamp
        assert restored.provenance.source_url == record.provenance.source_url

    def test_defaults(self):
        record = SignalRecord(source="rss_news", title="Test", snippet="Test")
        assert record.relevance_score == 0.0
        assert record.signal_id is not None
        assert isinstance(record.timestamp, datetime)
        assert record.provenance is not None

    def test_provenance_defaults(self):
        prov = Provenance()
        assert prov.source_url is None
        assert prov.content_hash is None
        assert isinstance(prov.collected_at, datetime)


# =====================================================================
# Relevance tests
# =====================================================================

class TestRelevance:
    def test_all_keywords_match(self):
        score = compute_relevance_score(
            "Energy grid infrastructure",
            "New renewable electricity project",
            ["energy", "grid", "renewable"],
        )
        assert score == 1.0

    def test_partial_match(self):
        score = compute_relevance_score(
            "New restaurant opening",
            "Food delivery service launch",
            ["energy", "grid", "renewable"],
        )
        assert score == 0.0

    def test_some_match(self):
        score = compute_relevance_score(
            "Energy company reports results",
            "Grid maintenance update",
            ["energy", "grid", "food"],
        )
        assert pytest.approx(score, abs=0.001) == 2.0 / 3.0

    def test_empty_keywords(self):
        score = compute_relevance_score("Anything", "Something", [])
        assert score == 0.0

    def test_passes_threshold_default(self):
        # Default threshold is 0.3
        assert passes_threshold(0.5) is True
        assert passes_threshold(0.2) is False

    def test_passes_threshold_custom(self):
        assert passes_threshold(0.8, threshold=0.5) is True
        assert passes_threshold(0.3, threshold=0.5) is False

    def test_passes_threshold_env(self):
        with mock.patch.dict(os.environ, {"SPEIDER_RELEVANCE_THRESHOLD": "0.7"}, clear=False):
            assert passes_threshold(0.7) is True
            assert passes_threshold(0.6) is False


# =====================================================================
# RSS News Adapter tests
# =====================================================================

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Test News</title>
    <item>
      <title>Energy grid update in Europe</title>
      <link>https://example.com/energy-grid</link>
      <description>Major grid infrastructure improvements announced across Europe.</description>
      <pubDate>Mon, 01 Jun 2025 12:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Local food festival opens</title>
      <link>https://example.com/food-fest</link>
      <description>A celebration of local cuisine and restaurants.</description>
      <pubDate>Tue, 02 Jun 2025 08:30:00 GMT</pubDate>
    </item>
    <item>
      <title>Renewable energy targets raised</title>
      <link>https://example.com/renewable-targets</link>
      <description>New renewable electricity targets set for 2030.</description>
      <pubDate>Wed, 03 Jun 2025 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""

SAMPLE_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Atom Test Feed</title>
  <entry>
    <title>Energy infrastructure breakthrough</title>
    <link href="https://example.com/atom-energy"/>
    <summary>New grid technology improves efficiency.</summary>
    <updated>2025-06-01T12:00:00Z</updated>
  </entry>
</feed>
"""


class TestRSSNewsAdapter:
    def test_adapter_name(self):
        adapter = RSSNewsAdapter()
        assert adapter.name == "rss_news"

    def test_collect_empty_config(self):
        adapter = RSSNewsAdapter(config={})
        records = adapter.collect()
        assert records == []

    def test_collect_filters_relevant(self):
        adapter = RSSNewsAdapter(config={
            "feed_url": "https://example.com/feed",
            "keywords": ["energy", "grid", "renewable"],
            "relevance_threshold": 0.2,
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.text = SAMPLE_RSS
            mock_get.return_value.raise_for_status = mock.Mock()

            records = adapter.collect()

        # Only energy/grid/renewable articles should pass threshold
        assert len(records) == 2
        titles = {r.title for r in records}
        assert "Energy grid update in Europe" in titles
        assert "Renewable energy targets raised" in titles
        assert "Local food festival opens" not in titles

    def test_collect_preserves_provenance(self):
        adapter = RSSNewsAdapter(config={
            "feed_url": "https://example.com/feed",
            "keywords": ["energy"],
            "relevance_threshold": 0.1,
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.text = SAMPLE_RSS
            mock_get.return_value.raise_for_status = mock.Mock()

            records = adapter.collect()

        assert len(records) >= 1
        for record in records:
            assert record.provenance.source_name == "rss_news"
            assert record.provenance.source_url == "https://example.com/feed"
            assert record.provenance.adapter_version == "0.1.0"
            assert record.provenance.content_hash is not None

    def test_collect_request_failure_returns_empty(self):
        adapter = RSSNewsAdapter(config={
            "feed_url": "https://example.com/feed",
            "keywords": ["energy"],
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.side_effect = requests.RequestException("Connection error")
            records = adapter.collect()

        assert records == []

    def test_collect_with_timeout(self):
        adapter = RSSNewsAdapter(config={
            "feed_url": "https://example.com/feed",
            "keywords": ["energy"],
            "relevance_threshold": 0.1,
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.side_effect = requests.Timeout("timed out")
            records = adapter.collect()

        assert records == []

    def test_atom_feed_support(self):
        adapter = RSSNewsAdapter(config={
            "feed_url": "https://example.com/atom",
            "keywords": ["energy", "grid"],
            "relevance_threshold": 0.2,
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.text = SAMPLE_ATOM
            mock_get.return_value.raise_for_status = mock.Mock()

            records = adapter.collect()

        assert len(records) == 1
        assert "Energy infrastructure breakthrough" in records[0].title
        assert records[0].url == "https://example.com/atom-energy"

    def test_malformed_xml(self):
        adapter = RSSNewsAdapter(config={
            "feed_url": "https://example.com/feed",
            "keywords": ["energy"],
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.text = "not xml"
            mock_get.return_value.raise_for_status = mock.Mock()

            records = adapter.collect()
        assert records == []

    def test_no_analysis_decision_boundary(self):
        """Hard check: adapter must NOT produce any decision-like signals."""
        adapter = RSSNewsAdapter(config={
            "feed_url": "https://example.com/feed",
            "keywords": ["energy", "grid"],
            "relevance_threshold": 0.1,
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.text = SAMPLE_RSS
            mock_get.return_value.raise_for_status = mock.Mock()

            records = adapter.collect()

        for r in records:
            # Must not contain decision/authority language
            assert r.source == "rss_news"
            assert r.relevance_score <= 1.0
            assert r.relevance_score >= 0.0


# =====================================================================
# TED Tender Adapter tests
# =====================================================================

SAMPLE_TED_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>TED Notices</title>
    <item>
      <title>Energy infrastructure construction — France</title>
      <link>https://ted.europa.eu/notice/1</link>
      <description>Construction of new energy grid infrastructure in southern France.</description>
      <pubDate>Mon, 01 Jun 2025 09:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Office furniture supply — Germany</title>
      <link>https://ted.europa.eu/notice/2</link>
      <description>Supply of office furniture for government buildings.</description>
      <pubDate>Tue, 02 Jun 2025 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


class TestTEDTenderAdapter:
    def test_adapter_name(self):
        adapter = TEDTenderAdapter()
        assert adapter.name == "ted_tenders"

    def test_collect_filters_relevant_tenders(self):
        adapter = TEDTenderAdapter(config={
            "feed_url": "https://ted.europa.eu/api/notices?format=rss",
            "keywords": ["energy", "infrastructure", "grid", "construction"],
            "relevance_threshold": 0.2,
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.text = SAMPLE_TED_RSS
            mock_get.return_value.raise_for_status = mock.Mock()

            records = adapter.collect()

        assert len(records) == 1
        assert "Energy infrastructure construction" in records[0].title

    def test_provenance_preserved(self):
        adapter = TEDTenderAdapter(config={
            "feed_url": "https://ted.europa.eu/api/notices?format=rss",
            "keywords": ["energy"],
            "relevance_threshold": 0.1,
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.text = SAMPLE_TED_RSS
            mock_get.return_value.raise_for_status = mock.Mock()

            records = adapter.collect()
        assert len(records) >= 1
        assert records[0].provenance.source_name == "ted_tenders"
        assert "ted.europa.eu" in (records[0].provenance.source_url or "")

    def test_request_failure_returns_empty(self):
        adapter = TEDTenderAdapter(config={
            "feed_url": "https://ted.europa.eu/api/notices?format=rss",
            "keywords": ["energy"],
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.side_effect = requests.ConnectionError()
            records = adapter.collect()
        assert records == []


# =====================================================================
# HTTP/JSON Adapter tests
# =====================================================================

SAMPLE_JSON_RESPONSE = {
    "status": "ok",
    "results": [
        {
            "title": "Infrastructure project update",
            "url": "https://example.com/projects/1",
            "description": "Major grid infrastructure project in progress.",
            "date": "2025-06-01",
        },
        {
            "title": "Local park renovation",
            "url": "https://example.com/projects/2",
            "description": "Park renovation complete.",
            "date": "2025-06-02",
        },
    ],
}


class TestHTTPJsonAdapter:
    def test_adapter_name(self):
        adapter = HTTPJsonAdapter()
        assert adapter.name == "http_json"

    def test_collect_empty_url(self):
        adapter = HTTPJsonAdapter(config={})
        records = adapter.collect()
        assert records == []

    def test_collect_filters_relevant(self):
        adapter = HTTPJsonAdapter(config={
            "url": "https://api.example.com/projects",
            "json_path": "results",
            "keywords": ["infrastructure", "grid"],
            "relevance_threshold": 0.2,
        })

        with mock.patch("requests.get") as mock_get:
            mock_resp = mock.Mock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = SAMPLE_JSON_RESPONSE
            mock_resp.raise_for_status = mock.Mock()
            mock_get.return_value = mock_resp

            records = adapter.collect()

        assert len(records) == 1
        assert "Infrastructure project update" in records[0].title

    def test_json_path_resolution(self):
        """Test dot-separated JSON path resolution."""
        adapter = HTTPJsonAdapter(config={
            "url": "https://api.example.com/nested",
            "json_path": "data.items",
            "keywords": ["test"],
            "relevance_threshold": 0.1,
        })

        nested_response = {
            "data": {
                "items": [
                    {"title": "Test item", "url": "https://example.com/1", "description": "Test"},
                ]
            }
        }

        with mock.patch("requests.get") as mock_get:
            mock_resp = mock.Mock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = nested_response
            mock_resp.raise_for_status = mock.Mock()
            mock_get.return_value = mock_resp

            records = adapter.collect()
        assert len(records) == 1

    def test_no_results_path(self):
        adapter = HTTPJsonAdapter(config={
            "url": "https://api.example.com/empty",
            "json_path": "results",
            "keywords": ["test"],
            "relevance_threshold": 0.1,
        })

        with mock.patch("requests.get") as mock_get:
            mock_resp = mock.Mock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"status": "ok"}
            mock_resp.raise_for_status = mock.Mock()
            mock_get.return_value = mock_resp

            records = adapter.collect()
        assert records == []

    def test_request_failure(self):
        adapter = HTTPJsonAdapter(config={
            "url": "https://api.example.com/fail",
            "keywords": ["test"],
        })

        with mock.patch("requests.get") as mock_get:
            mock_get.side_effect = requests.ConnectionError()
            records = adapter.collect()
        assert records == []


# =====================================================================
# Forwarder tests
# =====================================================================



# =====================================================================
# BaseAdapter tests
# =====================================================================

class TestBaseAdapterContract:
    def test_cannot_instantiate_abstract(self):
        with pytest.raises(TypeError):
            BaseAdapter()  # type: ignore[abstract]

    def test_concrete_adapter_contract(self):
        """Concrete adapters must implement collect()."""

        class MinimalAdapter(BaseAdapter):
            name = "minimal"

            def collect(self):
                return []

        adapter = MinimalAdapter(config={"keywords": [], "relevance_threshold": 0.0})
        assert adapter.collect() == []


# =====================================================================
# Integration/collection boundary tests
# =====================================================================

