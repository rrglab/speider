"""Rule-based strategic dependency analysis for normalised Speider signals.

This layer consumes observations; it does not turn collection into verification.
Every result remains explicitly ``observed`` until an independent qualification
step attaches stronger evidence.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Iterable

from .signal import SignalRecord


@dataclass(frozen=True)
class SovereigntyFinding:
    signal_id: str
    title: str
    url: str | None
    source: str
    domains: tuple[str, ...]
    severity: int
    exposure: int
    urgency: int
    reversibility: int
    score: float
    dependency: str
    breakpoint: str
    action: str
    evidence_status: str = "observed"

    def to_dict(self) -> dict:
        result = asdict(self)
        result["domains"] = list(self.domains)
        return result


@dataclass(frozen=True)
class _Rule:
    domain: str
    keywords: tuple[str, ...]
    dependency: str
    breakpoint: str
    action: str
    severity: int


RULES = (
    _Rule("geopolitics", ("war", "sanction", "nato", "russia", "ukraine", "china", "taiwan"),
          "political alignment and access", "sanctions, conflict or diplomatic coercion",
          "map exposure and prepare provider or market alternatives", 4),
    _Rule("critical-materials", ("rare earth", "lithium", "cobalt", "raw material", "mineral"),
          "critical raw-material supply", "export control or concentrated supply interruption",
          "identify substitution, stock and second-source options", 5),
    _Rule("semiconductors", ("chip", "semiconductor", "microelectronic", "foundry", "gpu", "npu"),
          "compute and component supply", "export control, fab outage or allocation failure",
          "measure joule/token exposure and qualify alternative silicon paths", 5),
    _Rule("energy", ("energy", "electricity", "power", "grid", "gas", "nuclear"),
          "energy and grid availability", "price shock, curtailment or physical disruption",
          "recalculate compute economics and secure flexible supply", 4),
    _Rule("trade-industrial", ("subsid", "dumping", "tariff", "trade", "manufacturing", "overcapacity"),
          "industrial capacity and market access", "subsidised competition or trade restriction",
          "separate price advantage from strategic dependency and diversify production", 3),
    _Rule("ai-sovereignty", ("model", "ai", "cloud", "data", "cyber", "inference", "open source"),
          "models, data and execution infrastructure", "provider policy change, outage or lock-in",
          "preserve portable competence and test provider substitution", 4),
)


def analyse_signal(signal: SignalRecord) -> SovereigntyFinding | None:
    """Classify one signal without asserting that its claims are true."""

    text = f"{signal.title} {signal.snippet}".lower()
    matched = [
        rule for rule in RULES
        if any(re.search(rf"\b{re.escape(keyword)}\b", text) for keyword in rule.keywords)
    ]
    if not matched:
        return None

    domains = tuple(dict.fromkeys(rule.domain for rule in matched))
    severity = min(5, max(rule.severity for rule in matched))
    exposure = min(5, len(matched) + 1)
    urgency = 4 if any(word in text for word in ("today", "immediate", "attack", "ban", "sanction", "outage")) else 2
    reversibility = 2 if any(word in text for word in ("war", "attack", "outage", "ban")) else 3
    score = round((severity * exposure * urgency) / reversibility, 2)
    return SovereigntyFinding(
        signal_id=signal.signal_id,
        title=signal.title,
        url=signal.url,
        source=signal.source,
        domains=domains,
        severity=severity,
        exposure=exposure,
        urgency=urgency,
        reversibility=reversibility,
        score=score,
        dependency="; ".join(dict.fromkeys(rule.dependency for rule in matched)),
        breakpoint="; ".join(dict.fromkeys(rule.breakpoint for rule in matched)),
        action="; ".join(dict.fromkeys(rule.action for rule in matched)),
    )


def analyse_signals(signals: Iterable[SignalRecord]) -> list[SovereigntyFinding]:
    """Analyse and score signals, highest strategic exposure first."""

    findings = [finding for signal in signals if (finding := analyse_signal(signal)) is not None]
    return sorted(findings, key=lambda finding: finding.score, reverse=True)
