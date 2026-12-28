from datetime import UTC, datetime, timedelta
import pytest
from speider.trending import collect_trending

HTML = """<article class="Box-row"><h2><a href="/Owner/repo">repo</a></h2></article>
<article class="Box-row"><h2><a href="/owner/repo">dup</a></h2></article>
<article class="Box-row"><h2><a href="//evil.test/x">bad</a></h2></article>
<article class="Box-row"><h2><a href="/Team/other">other</a></h2></article>"""
NOW = datetime(2026, 12, 28, tzinfo=UTC)

def test_chart_observation_and_day_identity():
    a = collect_trending(fetch=lambda _: HTML, now=NOW)
    assert [r.title for r in a] == ["Owner/repo", "Team/other"]
    assert a[0].timestamp == NOW == a[0].provenance.collected_at
    assert a[0].evidence["timestamp_kind"] == "chart_snapshot"
    assert a[0].evidence["standing"] == "unqualified_public_observation"
    assert a[0].signal_id == collect_trending(fetch=lambda _: HTML, now=NOW)[0].signal_id
    assert a[0].signal_id != collect_trending(fetch=lambda _: HTML, now=NOW+timedelta(days=1))[0].signal_id

def test_bounds_and_source_failure():
    urls = []
    assert len(collect_trending(fetch=lambda u: urls.append(u) or HTML,
                                limit=1, period="weekly", language="C++", now=NOW)) == 1
    assert urls == ["https://github.com/trending/C%2B%2B?since=weekly"]
    for opts in ({"limit": 0}, {"period": "yearly"}, {"language": "../x"}):
        with pytest.raises(ValueError):
            collect_trending(fetch=lambda _: HTML, **opts)
    with pytest.raises(ValueError):
        collect_trending(fetch=lambda _: "<html>rate limited</html>")
    def fail(_):
        raise OSError("unreachable")
    with pytest.raises(OSError):
        collect_trending(fetch=fail)
