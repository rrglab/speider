"""Normalised Speider observation record types.

``SignalRecord`` is the core output unit of Speider: a single discovered signal
from a public source, minimally relevance-filtered and ready for evidence
qualification.

Canonical downstream boundary:

    Speider observation -> Lobby Factory qualification -> downstream synthesis

BARO may receive the same raw record in parallel for observation, but such a
package must remain explicitly unqualified and carry no truth/admissibility
standing. Speider never turns collection confidence into evidence standing.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from math import isfinite
from typing import Any


@dataclass
class Provenance:
    """Provenance metadata for a signal record.

    Every extracted observation retains source URL (or source identifier),
    collection timestamp, content hash (if available), and adapter version.
    """

    source_url: str | None = None
    source_name: str = ""
    collected_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    content_hash: str | None = None
    adapter_version: str = "0.1.0"


@dataclass
class SignalRecord:
    """Normalised output record for a single collected observation.

    ``evidence`` contains collected source material that an evidence factory may
    inspect, such as full OCR text and page metadata. Speider transports this
    material only; it does not verify, admit, conclude, authorize, or decide.
    ``raw`` remains adapter-internal data.
    """

    source: str
    title: str
    snippet: str
    url: str | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    relevance_score: float = 0.0
    provenance: Provenance = field(default_factory=Provenance)
    evidence: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
    signal_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def __post_init__(self) -> None:
        score = self.relevance_score
        if isinstance(score, float) and not isfinite(score):
            raise ValueError(f"relevance_score must be finite, got {score!r}")
        if not isinstance(score, (int, float)) or score < 0.0 or score > 1.0:
            raise ValueError(f"relevance_score must be in [0, 1], got {score!r}")

    def to_dict(self) -> dict[str, Any]:
        """Serialise to dict (with ISO timestamps)."""

        data = asdict(self)
        data["timestamp"] = data["timestamp"].isoformat()
        data["provenance"]["collected_at"] = data["provenance"][
            "collected_at"
        ].isoformat()
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SignalRecord:
        """Deserialise from dict (with ISO timestamps)."""

        data = dict(data)
        if isinstance(data.get("timestamp"), str):
            data["timestamp"] = datetime.fromisoformat(data["timestamp"])
        if "provenance" in data and isinstance(
            data["provenance"].get("collected_at"), str
        ):
            data["provenance"]["collected_at"] = datetime.fromisoformat(
                data["provenance"]["collected_at"]
            )
        if "provenance" in data:
            data["provenance"] = Provenance(**data["provenance"])
        return cls(**data)
