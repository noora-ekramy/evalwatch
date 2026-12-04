# evalwatch

Regression tests, LLM-as-judge scoring, hallucination checks, and cost and latency tracking for RAG and agent pipelines.

You changed a prompt, swapped a model, or re-chunked your documents. Did answers get better or worse, and what does it cost now? evalwatch answers that on every commit, and keeps watching once the app is in production.

## Status

**In development — not ready for use yet.** Built in public, one step at a time.

| Piece | State |
|---|---|
| Project setup, CLI, tests, CI | Done |
| Golden test-set format and `evalwatch validate` | Done |
| Runner with per-request latency, tokens and cost (`evalwatch run`) | Done |
| Deterministic scorers (exact, regex, JSON schema, retrieval recall@k) | Next |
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

## Running a test set

Point evalwatch at your app, either a Python function or an HTTP endpoint, and it calls it once per case. It records the output, latency, tokens and cost for each case and saves the run as JSON.

```text
$ evalwatch run examples/datasets/support_faq.yaml \
    --target examples.support_bot:answer --pricing examples/prices.example.yaml
cases 5, errors 0
latency p50 25 ms, p95 25 ms
tokens in 396, out 83
cost $0.0001
saved  runs/support-faq-2026-12-05T...json
```

That uses a stand-in app bundled in [`examples/support_bot.py`](examples/support_bot.py), so it runs without an API key. For your own app:

```bash
# a Python function: fn(input) -> str | dict | evalwatch.Response
evalwatch run golden.yaml --target myapp.rag:answer --pricing prices.yaml

# a running service: POSTs {"input": ...}, reads JSON back
evalwatch run golden.yaml --url http://localhost:8000/chat --header "Authorization: Bearer $TOKEN"
```

Your function or endpoint can return just the answer, or a dict with `output` plus any of `model`, `usage` (`input_tokens`/`output_tokens`, or OpenAI-style `prompt_tokens`/`completion_tokens`), `retrieved_ids` and `retrieved_context`. Token counts and retrieval results feed the cost numbers and the retrieval scorers.

A case that raises an error is recorded and the run continues; the command exits 1 if any case failed. Use `--tag` to run a subset and `--concurrency` to control parallel requests.

**Prices.** evalwatch ships no built-in prices, because a stale price would make every cost number silently wrong. Put your provider's current prices in a small file (USD per 1M tokens); models without a price are reported as unpriced, never guessed:

```yaml
your-model-name: {input: 0.15, output: 0.60}
```

In Python:

```python
from evalwatch import CallableTarget, load_dataset, load_pricing, run

result = run(
    load_dataset("golden.yaml"), CallableTarget(answer), pricing=load_pricing("prices.yaml")
)
print(result.summary().format())
result.save("runs/baseline.json")
```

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
