import subprocess
import sys
from pathlib import Path

import pytest

from evalwatch import __version__
from evalwatch.cli import main


def test_version_flag_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"evalwatch {__version__}"


def test_no_command_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: evalwatch" in capsys.readouterr().out


def test_module_entry_point_runs() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "evalwatch", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.startswith("evalwatch ")


EXAMPLES = Path(__file__).parent.parent / "examples" / "datasets"


def test_validate_ok(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate", str(EXAMPLES / "support_faq.yaml")]) == 0
    out = capsys.readouterr().out
    assert "5 cases" in out
    assert "returns (2)" in out


def test_validate_reports_failures_and_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"input": "x"}\n', encoding="utf-8")
    good = EXAMPLES / "order_agent.jsonl"
    assert main(["validate", str(good), str(bad)]) == 1
    captured = capsys.readouterr()
    assert "ok   " in captured.out
    assert "FAIL " in captured.err
    assert "'id' is required" in captured.err
