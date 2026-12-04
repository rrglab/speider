# Speider

Collect public RSS/Atom, procurement and JSON API signals, normalize records and filter by explicit keywords. No model is required.

## Start here

```sh
git clone https://github.com/rrglab/speider.git
cd speider
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
python -m pytest -q
python examples/demo.py
```

Python 3.11+. The demo is offline. To collect a real public feed, instantiate `RSSNewsAdapter({"feed_url": "https://example.com/feed", "keywords": ["energy"], "relevance_threshold": 0.3})` with your actual feed URL and call `collect()`. `HTTPJsonAdapter` accepts a JSON endpoint and field mapping; `TEDTenderAdapter` handles public procurement feeds. An empty result may indicate a source or parsing failure, not absence of events. Missing source publication timestamps may fall back to collection time. No private integrations or forwarding service are included. Only use endpoints you are authorized to access.

**AI agent?** Read [AGENTS.md](AGENTS.md). MIT license.
