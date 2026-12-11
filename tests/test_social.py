from datetime import UTC, datetime
import pytest
from speider.social import collect, observation

DATE="2026-01-01T00:00:00Z"

def test_mastodon_public_only():
    p=dict(id="1",url="https://mastodon.social/@test/1",content="<p>AI &amp; data</p>",created_at=DATE,visibility="public")
    result=collect("mastodon","ai",fetch=lambda u:[p,{**p,"id":"2","visibility":"private"}],keywords=["AI"])
    assert len(result)==1 and result[0].snippet=="AI & data"
    assert result[0].timestamp==datetime(2026,1,1,tzinfo=UTC)
    assert result[0].relevance_score==1
    assert result[0].signal_id==collect("mastodon","ai",fetch=lambda u:[p])[0].signal_id

def test_bluesky_modes_dedupe():
    p=dict(uri="at://did:plc:abc/app.bsky.feed.post/123",record=dict(text="hello",createdAt=DATE))
    a=collect("bluesky_feed","example.com",fetch=lambda u:{"feed":[{"post":p}]})[0]
    b=collect("bluesky_search","hello",fetch=lambda u:{"posts":[p]})[0]
    assert a.signal_id==b.signal_id and a.url.endswith("/123")

def test_hn_bound():
    urls=[]
    def fetch(u):
        urls.append(u)
        return [1,2,3] if "topstories" in u else dict(type="story",title="AI",time=1)
    assert len(collect("hackernews",limit=2,fetch=fetch))==2
    assert len(urls)==3

def test_errors_explicit():
    with pytest.raises(ValueError): collect("mastodon","../private")
    with pytest.raises(ValueError): collect("hackernews",limit=101)
    with pytest.raises(KeyError): collect("bluesky_search","x",fetch=lambda u:{})
    with pytest.raises(ValueError): observation("a","b","https://example.org","x","2026-01-01")
    def fail(u): raise OSError("network")
    with pytest.raises(OSError): collect("mastodon","ai",fetch=fail)
