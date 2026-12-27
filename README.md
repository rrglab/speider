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

## Sovereignty intelligence

`speider.sovereignty` consumes normalized `SignalRecord` observations and produces rule-based strategic dependency findings across geopolitics, critical materials, semiconductors, energy, trade and AI infrastructure:

```python
from speider.sovereignty import analyse_signals

findings = analyse_signals(records)
```

The output preserves the boundary between collected observation and qualified evidence. Each finding is explicitly `observed` and retains the source URL, collection and signal timestamps, adapter version and content hash when supplied. Domains, exposure, severity, urgency, reversibility and the resulting score are heuristic indicators, not measured exposure or a verified risk assessment. Keyword and simple clause-local negation matching are conservative lexical rules; they do not establish the truth or full meaning of the source statement. Independent qualification remains outside Speider.

**AI agent?** Read [AGENTS.md](AGENTS.md). MIT license.

## Licensing transition (14 December 2026)
The existing MIT grant remains in force for previously licensed material. New, separately identified REHT-owned additions default to [RSAL 1.0](LICENSE-RSAL.txt), which permits free internal commercial use by up to two human users and requires a commercial license from the third. AI agents do not count. No contributor rights are claimed or changed. [Paid subscriptions](https://github.com/rrglab/rrglab/blob/main/COMMERCIAL-SUBSCRIPTION-POLICY.txt).
