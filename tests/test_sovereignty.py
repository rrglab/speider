from speider.signal import SignalRecord
from speider.sovereignty import analyse_signal, analyse_signals


def test_cross_domain_signal_is_scored_without_being_qualified():
    signal = SignalRecord(
        source="fixture",
        title="China export controls GPU chips",
        snippet="A new sanction affects semiconductor supply and cloud inference.",
        url="https://example.test/1",
    )

    finding = analyse_signal(signal)

    assert finding is not None
    assert set(finding.domains) == {"geopolitics", "semiconductors", "ai-sovereignty"}
    assert finding.evidence_status == "observed"
    assert finding.score == 26.67


def test_unmatched_signal_is_not_promoted_to_finding():
    signal = SignalRecord(source="fixture", title="Local gardening event", snippet="Community planting day")

    assert analyse_signal(signal) is None


def test_findings_are_sorted_by_exposure_score():
    signals = [
        SignalRecord(source="fixture", title="Energy price update", snippet="power market changes"),
        SignalRecord(source="fixture", title="Immediate chip export ban", snippet="semiconductor sanction outage"),
    ]

    findings = analyse_signals(signals)

    assert len(findings) == 2
    assert findings[0].score >= findings[1].score
