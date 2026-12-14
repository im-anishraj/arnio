"""The local demo should never need external data or block a script."""

from __future__ import annotations

import json
import subprocess
import sys
import sysconfig
from pathlib import Path
from unittest.mock import Mock

import pytest

from arnio import _updates, cli


def test_demo_uses_real_plans_without_network_or_files(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("unexpected prompt"))
    monkeypatch.setattr(_updates, "notify_if_outdated", lambda: pytest.fail("network"))
    assert cli.main(["demo", "--no-input"]) == 0
    output = capsys.readouterr()
    assert "DATA DOCTOR" in output.out
    assert "BLOCKED" in output.out and "Asha to Ravi" in output.out
    assert "15,000" in output.out and "8,000" in output.out
    assert "arnio doctor" in output.out and not output.err
    assert cli.main(["demo", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    lower, original = data["lowercase_join"], data["original_key_join"]
    assert lower["rows"] == original["rows"] == 3
    assert lower["total"] == original["total"] == 15000
    assert lower["order"] == original["order"] == 101
    assert lower["reassigned_amount"] == 8000
    assert lower["blocked"] and lower["customer"] == "Ravi"
    assert not original["blocked"] and original["customer"] == "Asha"
    assert original["unused_customers"] == 1
    assert any(
        f["issue"] == "Surrounding whitespace" for f in data["doctor"]["findings"]
    )
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("answer", ["yes", "no", "", EOFError(), KeyboardInterrupt()])
def test_interactive_question_and_fallback(monkeypatch, capsys, answer):
    monkeypatch.delenv("CI", raising=False)
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: True)
    monkeypatch.setattr(sys, "argv", ["arnio", "demo"])
    prompt = (
        Mock(side_effect=answer)
        if isinstance(answer, BaseException)
        else Mock(return_value=answer)
    )
    monkeypatch.setattr("builtins.input", prompt)
    assert cli.main() == 0
    prompt.assert_called_once()
    text = capsys.readouterr().out
    assert "BLOCKED" in text
    assert ("Good catch" in text) == (answer == "no")
    assert ("The totals look right" in text) == (answer == "yes")


@pytest.mark.parametrize("mode", ["ci", "redirect", "--json", "--no-input"])
def test_automated_demo_never_prompts(monkeypatch, mode):
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: mode != "redirect")
    monkeypatch.setenv("CI", "1" if mode == "ci" else "")
    args = ["arnio", "demo"]
    if mode.startswith("--"):
        args.append(mode)
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("unexpected prompt"))
    assert cli.main() == 0


def test_installed_entry_points(tmp_path):
    launcher = Path(sysconfig.get_path("scripts")) / (
        "arnio.exe" if sys.platform == "win32" else "arnio"
    )

    def run(*args):
        return subprocess.run(
            args,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
            stdin=subprocess.DEVNULL,
        ).stdout

    assert "BLOCKED" in run(launcher, "demo")
    assert json.loads(run(sys.executable, "-I", "-m", "arnio", "demo", "--json"))[
        "lowercase_join"
    ]["blocked"]
    data = tmp_path / "test.csv"
    data.write_text("id,email\n1,bad\n", encoding="utf8")
    assert json.loads(run(launcher, "doctor", data, "--json"))["invalid_emails"] == 1
