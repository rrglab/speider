"""Minimal keyword relevance filter.

No ML, no conclusions, no decisions. Just word-list matching with a
configurable threshold. Speider collects and filters; BARO scores.

The filter uses the allowlist from the adapter config (see sources.yaml).
Each adapter carries its own list of relevant keywords. The relevance check
scores each signal by counting how many allowlist keywords appear in the
title + snippet, normalised to [0.0, 1.0].

CANONICAL RULES:
- Threshold comes from SPEIDER_RELEVANCE_THRESHOLD env var, default 0.3.
- No scoring beyond keyword matching.
- Never concludes or decides — only passes/does-not-pass threshold.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence


def _default_threshold() -> float:
    raw = os.environ.get("SPEIDER_RELEVANCE_THRESHOLD", "0.3")
    try:
        return max(0.0, min(1.0, float(raw)))
    except (ValueError, TypeError):
        return 0.3


def compute_relevance_score(
    title: str,
    snippet: str,
    keywords: Sequence[str],
) -> float:
    """Score a signal's relevance against a keyword allowlist.

    Returns a float in [0.0, 1.0]:
      - 0.0 if no keywords match.
      - 1.0 if all keywords match (unlikely in practice; capped at 1.0).
      - Fraction = (matched_keywords / total_keywords).

    Matching is case-insensitive, word-boundary-aware.
    """
    if not keywords:
        return 0.0

    text = f"{title} {snippet}".lower()
    matched = 0
    total = len(keywords)

    for kw in keywords:
        pattern = re.compile(r"\b" + re.escape(kw.lower()) + r"\b")
        if pattern.search(text):
            matched += 1

    return min(1.0, matched / total) if total > 0 else 0.0


def passes_threshold(
    score: float,
    threshold: float | None = None,
) -> bool:
    """Check if a relevance score passes the configured threshold."""
    if threshold is None:
        threshold = _default_threshold()
    return score >= threshold
