# evalwatch

Regression tests, LLM-as-judge scoring, hallucination checks, and cost and latency tracking for RAG and agent pipelines.

You changed a prompt, swapped a model, or re-chunked your documents. Did answers get better or worse, and what does it cost now? evalwatch answers that on every commit, and keeps watching once the app is in production.

## Status

**In development — not ready for use yet.** Built in public, one step at a time.

| Piece | State |
|---|---|
| Project setup, CLI, tests, CI | Done |
| Golden test-set format | Next |
| Runner with per-request cost and latency | Planned |
| Deterministic scorers (exact, regex, JSON schema, retrieval recall@k) | Planned |
| LLM-as-judge scoring | Planned |
| Groundedness / hallucination checks | Planned |
| Regression gate for CI | Planned |
| Reports and production monitoring | Planned |
| Demo with published results | Planned |

## Development

```bash
git clone https://github.com/noora-ekramy/evalwatch.git
cd evalwatch
uv sync
uv run pytest
uv run evalwatch --version
```

## License

MIT
