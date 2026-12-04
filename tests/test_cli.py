import subprocess
import sys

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
