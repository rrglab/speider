"""Rule-based strategic dependency analysis for normalised Speider signals.

This layer consumes observations; it does not turn collection into verification.
Every result remains explicitly ``observed`` until an independent qualification
step attaches stronger evidence.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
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
    signal_timestamp: str | None = None
    source_collected_at: str | None = None
    source_content_hash: str | None = None
    source_url: str | None = None
    source_adapter_version: str | None = None
    evidence_status: str = field(default="observed", init=False)

    def to_dict(self) -> dict:
        result = asdict(self)
        result["domains"] = list(self.domains)
        # A finding is an observation, not an authority to qualify it.
        result["evidence_status"] = "observed"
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
    _Rule("geopolitics", ("war", "wars", "sanction", "sanctions", "nato", "russia", "ukraine", "china", "taiwan"),
          "political alignment and access", "sanctions, conflict or diplomatic coercion",
          "map exposure and prepare provider or market alternatives", 4),
    _Rule("critical-materials", ("rare earth", "rare earths", "lithium", "cobalt", "raw material", "raw materials", "mineral", "minerals"),
          "critical raw-material supply", "export control or concentrated supply interruption",
          "identify substitution, stock and second-source options", 5),
    _Rule("semiconductors", ("chip", "chips", "semiconductor", "semiconductors", "microelectronic", "microelectronics", "foundry", "foundries", "gpu", "gpus", "npu", "npus"),
          "compute and component supply", "export control, fab outage or allocation failure",
          "measure joule/token exposure and qualify alternative silicon paths", 5),
    _Rule("energy", ("energy", "electricity", "power", "grid", "gas", "nuclear"),
          "energy and grid availability", "price shock, curtailment or physical disruption",
          "recalculate compute economics and secure flexible supply", 4),
    _Rule("trade-industrial", ("subsidy", "subsidies", "subsidised", "subsidized", "dumping", "tariff", "tariffs", "trade", "manufacturing", "overcapacity"),
          "industrial capacity and market access", "subsidised competition or trade restriction",
          "separate price advantage from strategic dependency and diversify production", 3),
    _Rule("ai-sovereignty", ("model", "models", "ai", "cloud", "data", "cyber", "inference", "open source"),
          "models, data and execution infrastructure", "provider policy change, outage or lock-in",
          "preserve portable competence and test provider substitution", 4),
)


def _has_keyword(text: str, keywords: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(word)}\b", text) for word in keywords)


def _has_incident(text: str, words: tuple[str, ...]) -> bool:
    """Conservative lexical modifier, not a semantic fact or risk assessment.

    Suppress simple, explicit preceding negation within a clause. A different
    clause can still contain a positive occurrence; full linguistic scope is
    deliberately not inferred.
    """
    pattern = r"\b(?:" + "|".join(re.escape(word) for word in words) + r")\b"
    for clause in re.split(r"[.!?;,:]|\b(?:but|however|although)\b", text):
        for match in re.finditer(pattern, clause):
            previous = re.findall(r"\b[\w]+\b", clause[:match.start()])[-6:]
            if not any(word in {"no", "not", "without", "never"} for word in previous):
                return True
    return False


def analyse_signal(signal: SignalRecord) -> SovereigntyFinding | None:
    """Classify one signal without asserting that its claims are true."""

    text = f"{signal.title} {signal.snippet}".lower()
    modifier_text = f"{signal.title}. {signal.snippet}".lower()
    matched = [
        rule for rule in RULES
        if _has_keyword(text, rule.keywords)
    ]
    if not matched:
        return None

    domains = tuple(dict.fromkeys(rule.domain for rule in matched))
    severity = min(5, max(rule.severity for rule in matched))
    exposure = min(5, len(matched) + 1)
    urgency = 4 if _has_incident(modifier_text, ("today", "immediate", "attack", "attacks", "ban", "bans",
                                           "sanction", "sanctions", "outage", "outages")) else 2
    reversibility = 2 if _has_incident(modifier_text, ("war", "wars", "attack", "attacks",
                                                 "outage", "outages", "ban", "bans")) else 3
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
        signal_timestamp=signal.timestamp.isoformat(),
        source_collected_at=signal.provenance.collected_at.isoformat(),
        source_content_hash=signal.provenance.content_hash,
        source_url=signal.provenance.source_url,
        source_adapter_version=signal.provenance.adapter_version,
    )

def analyse_signals(signals: Iterable[SignalRecord]) -> list[SovereigntyFinding]:
    """Rank observation candidates by heuristic score, not measured exposure."""

    findings = [finding for signal in signals if (finding := analyse_signal(signal)) is not None]
    return sorted(findings, key=lambda finding: finding.score, reverse=True)
