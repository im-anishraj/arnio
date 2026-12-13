"""Command behavior and real entry points in editable and wheel installs."""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

import pandas as pd
import pytest

import arnio as ar
from arnio import cli


def test_no_arguments_show_help(capsys):
    assert cli.main([]) == 0
    output = capsys.readouterr()
    assert not output.err
    for item in ("usage: arnio", "-v", "--version", "steps", "info"):
        assert item in output.out
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == output.out


@pytest.mark.parametrize("command", ["steps", "info"])
def test_command_help(command, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([command, "--help"])
    assert exc.value.code == 0
    output = capsys.readouterr()
    assert f"arnio {command}" in output.out
    assert "--json" in output.out
    assert not output.err


@pytest.mark.parametrize(
    "args", [["step"], ["--ver"], ["steps", "--js"], ["info", "input.csv"]]
)
def test_invalid_usage(args, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(args)
    assert exc.value.code == 2
    output = capsys.readouterr()
    assert not output.out
    assert "usage: arnio" in output.err
    assert "error:" in output.err


def test_steps_follow_the_registry_without_executing_steps(capsys):
    def custom_step(adapter):
        """A short summary.

        This line should stay out of the listing.
        """
        pytest.fail("Listing a step must never run it")

    ar.register_step("cli_test_step", custom_step)
    try:
        assert cli.main(["steps"]) == 0
        lines = capsys.readouterr().out.splitlines()
        assert [line.split()[0] for line in lines] == ar.list_steps()
        line = next(line for line in lines if line.startswith("cli_test_step "))
        assert line.endswith("A short summary.")
        assert cli.main(["steps", "--json"]) == 0
        assert json.loads(capsys.readouterr().out) == ar.list_steps()
    finally:
        ar.unregister_step("cli_test_step")


@pytest.mark.parametrize("yaml_version", ["6.0.1", None])
def test_info_uses_active_environment(yaml_version, monkeypatch, capsys):
    def get_version(package):
        assert package == "PyYAML"
        if yaml_version is None:
            raise metadata.PackageNotFoundError(package)
        return yaml_version

    monkeypatch.setattr(cli, "version", get_version)
    assert cli.main(["info"]) == 0
    assert (yaml_version or "not installed") in capsys.readouterr().out
    assert cli.main(["info", "--json"]) == 0
    output = capsys.readouterr()
    assert not output.err
    assert json.loads(output.out) == {
        "arnio": ar.__version__,
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "pyyaml": yaml_version,
        "platform": platform.system(),
        "steps": len(ar.list_steps()),
    }


def test_installed_commands_outside_checkout(tmp_path):
    # Exercise the generated launcher from this interpreter, even when another
    # version of Arnio is first on PATH. CI runs this against the built wheel.
    launcher = Path(sysconfig.get_path("scripts")) / (
        "arnio.exe" if sys.platform == "win32" else "arnio"
    )
    assert launcher.is_file(), f"Missing {launcher}. Run python -m pip install ."

    def run(*args):
        result = subprocess.run(
            args, cwd=tmp_path, capture_output=True, text=True, timeout=30, check=True
        )
        return result.stdout.strip()

    expected = f"arnio {metadata.version('arnio')}"
    assert run(launcher, "--version") == run(launcher, "-v") == expected
    assert run(sys.executable, "-I", "-m", "arnio", "--version") == expected
    assert "usage: arnio" in run(launcher, "--help")
    lines = run(launcher, "steps").splitlines()
    assert [row.split()[0] for row in lines] == ar.list_steps()
    assert ar.__version__ in run(launcher, "info")
