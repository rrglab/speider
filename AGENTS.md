# Agent entry point — speider

`src/` holds the feed adapters and normalization logic; `examples/demo.py` is offline. Read [README.md](README.md) for project scope.

## Verify locally

Use Python 3.11+ from a clean checkout. Run only the fixture commands below; report the exact revision, results and any skips.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
python -m pytest -q
python examples/demo.py
```

## Boundaries

Run the synthetic demo before trying a feed. Keep collection and publication timestamps distinct. An empty result can mean retrieval or parsing failure; it is not proof that nothing happened. Live collection requires an authorized endpoint.
