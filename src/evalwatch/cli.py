"""Command-line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from evalwatch import __version__
from evalwatch.dataset import DatasetError, load_dataset
from evalwatch.pricing import PricingError, PricingTable, load_pricing
from evalwatch.runner import load_run, run
from evalwatch.scorers import parse_scorer, score
from evalwatch.target import CallableTarget, HttpTarget, Target, TargetError, load_callable


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evalwatch",
        description="Evals and monitoring for RAG and agent pipelines.",
    )
    parser.add_argument("--version", action="version", version=f"evalwatch {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    validate = commands.add_parser(
        "validate",
        help="check that test-set files are well formed",
        description="Check that test-set files are well formed. Exits 1 if any file has problems.",
    )
    validate.add_argument("paths", nargs="+", metavar="FILE", help=".jsonl, .json, .yaml or .yml")

    run_cmd = commands.add_parser(
        "run",
        help="run a test set against your app and record outputs, latency, tokens and cost",
        description=(
            "Run every case in a test set against a target and save the results as JSON. "
            "Exits 1 if any case raised an error."
        ),
    )
    run_cmd.add_argument("dataset", metavar="DATASET", help="test-set file")
    where = run_cmd.add_mutually_exclusive_group(required=True)
    where.add_argument(
        "--target", metavar="MODULE:FUNCTION", help="Python function to call with each input"
    )
    where.add_argument("--url", help="HTTP endpoint to POST each input to as JSON")
    run_cmd.add_argument(
        "--header",
        action="append",
        default=[],
        metavar="'NAME: VALUE'",
        help="extra HTTP header for --url (repeatable)",
    )
    run_cmd.add_argument("--pricing", metavar="FILE", help="model prices (YAML or JSON)")
    run_cmd.add_argument("--concurrency", type=int, default=4, help="parallel requests (default 4)")
    run_cmd.add_argument(
        "--tag", action="append", default=[], help="only run cases with this tag (repeatable)"
    )
    run_cmd.add_argument(
        "--out", metavar="FILE", help="where to save results (default runs/<dataset>-<time>.json)"
    )

    score_cmd = commands.add_parser(
        "score",
        help="score a saved run with deterministic checks (exact, regex, JSON, retrieval)",
        description=(
            "Score a run saved by `evalwatch run` against its test set, print pass rates and "
            "the cases that failed, and save the scores as JSON."
        ),
    )
    score_cmd.add_argument("run_file", metavar="RUN", help="run file from `evalwatch run`")
    score_cmd.add_argument("dataset", metavar="DATASET", help="the test set the run used")
    score_cmd.add_argument(
        "-s",
        "--scorer",
        action="append",
        required=True,
        metavar="SPEC",
        help=(
            "exact, contains, contains-any, regex:PATTERN, json, json-schema:FILE, "
            "recall@K, mrr, mrr@K (repeatable)"
        ),
    )
    score_cmd.add_argument(
        "--out", metavar="FILE", help="where to save scores (default <RUN>.scores.json)"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "validate":
        return _validate(args.paths)
    if args.command == "run":
        return _run(args)
    if args.command == "score":
        return _score(args)
    parser.print_help()
    return 0


def _validate(paths: Sequence[str]) -> int:
    failed = 0
    for path in paths:
        try:
            dataset = load_dataset(path)
        except DatasetError as exc:
            failed += 1
            print(f"FAIL {exc}", file=sys.stderr)
            continue
        tags = ", ".join(f"{t} ({n})" for t, n in sorted(dataset.tag_counts().items()))
        summary = f"ok   {path}: {len(dataset)} cases"
        print(f"{summary}; tags: {tags}" if tags else summary)
    return 1 if failed else 0


def _run(args: argparse.Namespace) -> int:
    try:
        dataset = load_dataset(args.dataset)
        pricing = load_pricing(args.pricing) if args.pricing else PricingTable()
        target = _make_target(args)
    except (DatasetError, PricingError, TargetError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.tag:
        dataset = dataset.filter(tags=args.tag)
        if not len(dataset):
            print(f"error: no cases have all tags {args.tag}", file=sys.stderr)
            return 2
    if args.concurrency < 1:
        print("error: --concurrency must be at least 1", file=sys.stderr)
        return 2

    result = run(dataset, target, pricing=pricing, concurrency=args.concurrency)

    out = args.out or Path("runs") / f"{dataset.name}-{result.started_at.replace(':', '')}.json"
    saved = result.save(out)
    for r in result:
        if not r.ok:
            print(f"error  {r.case_id}: {r.error}", file=sys.stderr)
    print(result.summary().format())
    print(f"saved  {saved}")
    return 1 if result.summary().errors else 0


def _score(args: argparse.Namespace) -> int:
    try:
        run_result = load_run(args.run_file)
        dataset = load_dataset(args.dataset)
        scorers = [parse_scorer(spec) for spec in args.scorer]
        report = score(run_result, dataset, scorers)
    except (DatasetError, ValueError, ImportError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not report.cases:
        print("error: no case in the run has an id from this test set", file=sys.stderr)
        return 2

    for case_id, s in report.failures():
        print(f"fail   {s.scorer}  {case_id}: {s.reason}")
    if report.unmatched:
        print(f"note   {len(report.unmatched)} cases in the run are not in the test set")
    print(report.format())
    run_path = Path(args.run_file)
    out = args.out or run_path.with_name(f"{run_path.stem}.scores.json")
    print(f"saved  {report.save(out)}")
    return 0


def _make_target(args: argparse.Namespace) -> Target:
    if args.url:
        headers = {}
        for raw in args.header:
            name, sep, value = raw.partition(":")
            if not sep or not name.strip():
                raise TargetError(f"--header must look like 'Name: value', got {raw!r}")
            headers[name.strip()] = value.strip()
        return HttpTarget(args.url, headers=headers)
    # Like `uvicorn app:app`: make modules in the current directory importable.
    if os.getcwd() not in sys.path:
        sys.path.insert(0, os.getcwd())
    return CallableTarget(load_callable(args.target))


if __name__ == "__main__":
    raise SystemExit(main())
