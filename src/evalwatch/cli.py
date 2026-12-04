"""Command-line entry point."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from evalwatch import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evalwatch",
        description="Evals and monitoring for RAG and agent pipelines.",
    )
    parser.add_argument("--version", action="version", version=f"evalwatch {__version__}")
    parser.add_subparsers(dest="command", metavar="<command>")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
