"""Command-line entry point."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from evalwatch import __version__
from evalwatch.dataset import DatasetError, load_dataset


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "validate":
        return _validate(args.paths)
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


if __name__ == "__main__":
    raise SystemExit(main())
