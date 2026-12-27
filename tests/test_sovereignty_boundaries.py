from dataclasses import replace
from datetime import UTC, datetime

import pytest

from speider.signal import Provenance, SignalRecord
from speider.sovereignty import analyse_signal


@pytest.mark.parametrize(("title", "domain"), [
    ("Chips supply disruption", "semiconductors"),
    ("Semiconductors supply disruption", "semiconductors"),
    ("Foundries expand", "semiconductors"),
    ("Sanctions announced", "geopolitics"),
    ("Tariffs announced", "trade-industrial"),
    ("Subsidy announced", "trade-industrial"),
    ("Subsidies announced", "trade-industrial"),
    ("Rare earths supply", "critical-materials"),
    ("Raw materials supply", "critical-materials"),
    ("Models update", "ai-sovereignty"),
])
def test_ordinary_keyword_inflections_are_observed(title, domain):
    finding = analyse_signal(SignalRecord(source="fixture", title=title, snippet=""))
    assert finding is not None
    assert domain in finding.domains


@pytest.mark.parametrize("title", ["Cloud software update", "Cloud bank update", "Energy award"])
def test_incidental_substrings_do_not_raise_urgency(title):
    finding = analyse_signal(SignalRecord(source="fixture", title=title, snippet=""))
    assert finding is not None
    assert (finding.urgency, finding.reversibility, finding.score) == (2, 3, 5.33)


@pytest.mark.parametrize("title", ["No energy outage", "Energy grid without outages", "No evidence of an energy outage"])
def test_explicitly_negated_incident_does_not_raise_urgency(title):
    finding = analyse_signal(SignalRecord(source="fixture", title=title, snippet=""))
    assert finding is not None
    assert (finding.urgency, finding.reversibility) == (2, 3)


def test_actual_incident_is_still_elevated():
    finding = analyse_signal(SignalRecord(source="fixture", title="Energy outages", snippet=""))
    assert finding is not None
    assert (finding.urgency, finding.reversibility, finding.score) == (4, 2, 16.0)


def test_observation_cannot_be_promoted_by_replacing_label():
    finding = analyse_signal(SignalRecord(source="fixture", title="Energy update", snippet=""))
    assert finding is not None
    with pytest.raises((TypeError, ValueError)):
        replace(finding, evidence_status="qualified")


def test_serialized_finding_retains_source_binding():
    time = datetime(2026, 12, 27, 12, tzinfo=UTC)
    record = SignalRecord(source="fixture", title="Energy update", snippet="", timestamp=time,
                          provenance=Provenance(source_url="https://example.test/source",
                                                source_name="fixture source", collected_at=time,
                                                content_hash="a" * 64, adapter_version="1.0"))
    finding = analyse_signal(record)
    assert finding is not None
    payload = finding.to_dict()
    assert payload["signal_timestamp"] == time.isoformat()
    assert payload["source_collected_at"] == time.isoformat()
    assert payload["source_content_hash"] == "a" * 64
    assert payload["source_url"] == "https://example.test/source"
    assert payload["source_adapter_version"] == "1.0"
    assert payload["evidence_status"] == "observed"



def test_positive_clause_is_not_suppressed_by_prior_negation():
    finding = analyse_signal(SignalRecord(source="fixture", title="No energy outage yesterday, but energy outage today", snippet=""))
    assert finding is not None
    assert (finding.urgency, finding.reversibility) == (4, 2)


def test_missing_content_hash_remains_unknown():
    finding = analyse_signal(SignalRecord(source="fixture", title="Energy update", snippet=""))
    assert finding is not None
    assert finding.to_dict()["source_content_hash"] is None


def test_unrelated_word_does_not_match_domain():
    assert analyse_signal(SignalRecord(source="fixture", title="Championships", snippet="")) is None
