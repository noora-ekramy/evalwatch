# evalwatch

Regression tests, LLM-as-judge scoring, hallucination checks, and cost and latency tracking for RAG and agent pipelines.

You changed a prompt, swapped a model, or re-chunked your documents. Did answers get better or worse, and what does it cost now? evalwatch answers that on every commit, and keeps watching once the app is in production.

## Status

**In development — not ready for use yet.** Built in public, one step at a time.

| Piece | State |
|---|---|
| Project setup, CLI, tests, CI | Done |
| Golden test-set format and `evalwatch validate` | Done |
| Runner with per-request cost and latency | Next |
| Deterministic scorers (exact, regex, JSON schema, retrieval recall@k) | Planned |
| LLM-as-judge scoring | Planned |
| Groundedness / hallucination checks | Planned |
| Regression gate for CI | Planned |
| Reports and production monitoring | Planned |
| Demo with published results | Planned |

## Test sets

A test set is a list of cases in JSONL, JSON or YAML. Only `id` and `input` are required.

```yaml
name: support-faq
cases:
  - id: return-window
    input: How long do I have to return something?
    expected: 30 days from delivery          # reference answer: string, list of strings, or mapping
    context:                                 # passages a correct answer must be grounded in
      - Items can be returned within 30 days of delivery for a full refund.
    relevant_ids: [policy-returns]           # documents retrieval should return
    tags: [returns]
```

For agents, `input` and `expected` can be mappings, for example the tool call you expect:

```json
{"id": "cancel-order", "input": {"message": "Cancel my order 10433"}, "expected": {"tool": "cancel_order", "args": {"order_id": "10433"}}}
```

Check files before running them. Every problem is reported with its location, not just the first:

```text
$ evalwatch validate golden.jsonl
FAIL golden.jsonl: 3 problems
  - line 1 (id='a'): unknown field 'expcted' (did you mean 'expected'?)
  - line 2: 'id' is required and must be a non-empty string
  - line 3: duplicate id 'a' (first used at line 1)
```

In Python:

```python
from evalwatch import load_dataset

ds = load_dataset("examples/datasets/support_faq.yaml")
returns_only = ds.filter(tags=["returns"])
```

Full examples are in [`examples/datasets/`](examples/datasets/).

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
