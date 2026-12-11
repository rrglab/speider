"""Public community observations. No account access, posting or buying-intent inference."""
from datetime import UTC, datetime
from hashlib import sha256
from html import unescape
import json
import re
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from .signal import Provenance, SignalRecord
from .relevance import compute_relevance_score

def get_json(url):
    with urlopen(Request(url, headers={"User-Agent":"Speider/0.1 (public source collector)"}), timeout=12) as response:
        return json.load(response)

def clean(value):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())

def observation(source, ident, url, text, timestamp, keywords=()):
    if not ident or not url.startswith("https://") or not text.strip():
        raise ValueError("incomplete source observation")
    dt = datetime.fromisoformat(timestamp.replace("Z","+00:00"))
    if dt.tzinfo is None:
        raise ValueError("source timestamp requires timezone")
    text = clean(text)
    if not text:
        raise ValueError("empty observation")
    return SignalRecord(source=source, title=text[:160], snippet=text[:1500], url=url,
        timestamp=dt, relevance_score=compute_relevance_score(text,"",keywords),
        signal_id=sha256((source+":"+ident).encode()).hexdigest(),
        provenance=Provenance(source_url=url, source_name=source, collected_at=datetime.now(UTC),
            content_hash="sha256:"+sha256(text.encode()).hexdigest(), adapter_version="social-1"),
        evidence={"external_id":ident,"standing":"unqualified_public_observation"})

def collect(source, selector="", *, limit=15, keywords=(), fetch=get_json):
    """One bounded page; errors propagate to caller, never masquerade as no results."""
    if not isinstance(limit,int) or not 1<=limit<=100:
        raise ValueError("limit must be 1..100")
    if source=="mastodon":
        if not re.fullmatch(r"[\w-]+",selector):
            raise ValueError("hashtag required")
        # Fixed public instance; no arbitrary URL or private timeline.
        rows=fetch("https://mastodon.social/api/v1/timelines/tag/"+quote(selector)+"?"+urlencode({"limit":min(limit,40)}))
        if not isinstance(rows,list): raise ValueError("unexpected Mastodon response")
        return [observation(source,str(x["id"]),x["url"],x["content"],x["created_at"],keywords)
                for x in rows if x.get("visibility")=="public" and x.get("content") and x.get("url")]
    if source in ("bluesky_feed","bluesky_search"):
        if not selector.strip(): raise ValueError("selector required")
        method,param,field=("getAuthorFeed","actor","feed") if source=="bluesky_feed" else ("searchPosts","q","posts")
        payload=fetch("https://public.api.bsky.app/xrpc/app.bsky.feed."+method+"?"+urlencode({param:selector,"limit":limit}))
        rows=payload[field]
        if not isinstance(rows,list): raise ValueError("unexpected Bluesky response")
        posts=[x["post"] for x in rows] if field=="feed" else rows
        result=[]
        for x in posts:
            uri=x["uri"]
            match=re.fullmatch(r"at://(did:[a-z0-9:._%-]+)/app\.bsky\.feed\.post/([a-zA-Z0-9._~-]+)",uri)
            if not match: raise ValueError("unexpected post URI")
            if not x["record"].get("text","").strip(): continue
            result.append(observation("bluesky",uri,"https://bsky.app/profile/"+match[1]+"/post/"+match[2],
                x["record"]["text"],x["record"]["createdAt"],keywords))
        return result
    if source=="hackernews":
        if selector not in ("","topstories","newstories","askstories","showstories"):
            raise ValueError("unsupported HN feed")
        base="https://hacker-news.firebaseio.com/v0/"
        ids=fetch(base+(selector or "topstories")+".json")
        if not isinstance(ids,list): raise ValueError("unexpected HN response")
        result=[]
        for ident in ids[:limit]:
            if not isinstance(ident,int): raise ValueError("invalid item ID")
            x=fetch(base+"item/"+str(ident)+".json")
            if not x or x.get("deleted") or x.get("dead") or x.get("type")!="story" or not x.get("title"): continue
            result.append(observation(source,str(ident),"https://news.ycombinator.com/item?id="+str(ident),
                x["title"]+" "+x.get("text",""),datetime.fromtimestamp(x["time"],UTC).isoformat(),keywords))
        return result
    raise ValueError("unsupported source")
