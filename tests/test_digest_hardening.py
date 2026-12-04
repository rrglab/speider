"""Speider hardening: fail-closed digests and consistent content hashes."""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from speider.adapters import _content_hash
from speider.digest import canonical_digest, stable_json

_FULL_SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def test_stable_json_fails_closed_on_non_canonical_content():
    with pytest.raises(TypeError):
        stable_json({"at": datetime(2026, 8, 5, tzinfo=UTC)})


def test_canonical_digest_is_stable_across_key_order():
    assert canonical_digest({"b": 1, "a": 2}) == canonical_digest({"a": 2, "b": 1})


def test_content_hash_is_full_prefixed_sha256():
    digest = _content_hash("some content")
    assert _FULL_SHA256_RE.match(digest), f"got {digest!r}"
    assert _content_hash("some content") == _content_hash("some content")
    assert _content_hash("a") != _content_hash("b")


def test_all_content_hash_assignments_are_prefixed_full_sha256():
    """Regression gate: no adapter may emit a truncated or unprefixed hash."""
    root = Path(__file__).resolve().parents[1] / "src" / "speider"
    violations = []
    for path in list(root.glob("*.py")) + list(root.glob("connectors/*.py")):
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if "content_hash=" not in line:
                continue
            if "canonical_digest" not in line and (
                "[:16]" in line or "hexdigest()" in line and "sha256:" not in line
            ):
                violations.append(f"{path.name}:{lineno}: {line.strip()}")
    assert not violations, "unprefixed/truncated content_hash found:\n" + "\n".join(
        violations
    )
