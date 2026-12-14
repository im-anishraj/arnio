"""Exercise the public update check and terminal notices without contacting PyPI."""

from __future__ import annotations

import gzip
import io
import json
import os
import sys
import threading
import time
from unittest.mock import Mock

import pytest

import arnio as ar
from arnio import _updates, cli


def index(*files):
    return json.dumps({"name": "arnio", "files": files}).encode()


def wheel(version, **metadata):
    return {"filename": f"arnio-{version}-py3-none-any.whl", **metadata}


@pytest.fixture
def fetch(monkeypatch):
    monkeypatch.setattr(_updates, "__version__", "2.9.0")
    fetch = Mock(return_value=index(wheel("2.10.0")))
    monkeypatch.setattr(_updates, "_fetch_index", fetch)
    return fetch


def test_selects_newest_compatible_stable_release(fetch):
    fetch.return_value = index(
        wheel("2.10.0", **{"requires-python": ">=3.10"}),
        wheel("2.9.0"),
        wheel("3.0.0rc1"),
        wheel("3.0.0.dev1"),
        wheel("3.0.0+local"),
        wheel("3.0.1", yanked="broken wheel"),
        wheel("3.0.2", yanked=True),
        wheel("3.0.3", **{"requires-python": ">=4"}),
        wheel("3.0.4", **{"requires-python": "not a constraint"}),
        {"filename": "arnio-4.0.0-py2-none-any.whl"},
        {"filename": "unrelated-5.0.0.tar.gz"},
        {"filename": "invalid"},
        None,
    )
    result = ar.check_for_updates()
    assert result == ar.UpdateInfo("2.9.0", "2.10.0", True)
    assert "2.9.0" in str(result) and "2.10.0" in str(result)
    assert "python -m pip install --upgrade arnio" in str(result)


@pytest.mark.parametrize("latest", ["2.8.0", "2.9.0"])
def test_never_recommends_a_downgrade(fetch, latest):
    fetch.return_value = index({"filename": f"arnio-{latest}.tar.gz"})
    result = ar.check_for_updates()
    assert result == ar.UpdateInfo("2.9.0", latest, False)
    assert "up to date" in str(result)


@pytest.mark.parametrize(
    "data", [b"garbage", b"{}", b'{"name":"other"}', index(), index(wheel("3.0.0b1"))]
)
def test_inconclusive_is_distinct_from_current(fetch, data):
    fetch.return_value = data
    assert ar.check_for_updates() == ar.UpdateInfo("2.9.0", None, None)


@pytest.mark.parametrize("encoding", ["gzip", None])
def test_request_only_sends_the_project_path_and_accept_headers(monkeypatch, encoding):
    payload = index(wheel("3.0.0"))
    response = io.BytesIO(gzip.compress(payload) if encoding else payload)
    response.status = 200
    response.getheader = lambda name: encoding
    client = Mock()
    client.return_value.getresponse.return_value = response
    monkeypatch.setattr("http.client.HTTPSConnection", client)
    assert _updates._fetch_index() == payload
    client.assert_called_once_with("pypi.org", timeout=4)
    client.return_value.request.assert_called_once_with(
        "GET",
        "/simple/arnio/",
        headers={
            "Accept": "application/vnd.pypi.simple.v1+json",
            "Accept-Encoding": "gzip",
        },
    )
    client.return_value.close.assert_called_once()


@pytest.mark.parametrize(
    "status,payload",
    [(302, b""), (200, b"corrupt"), (200, gzip.compress(b"x" * (4 * 1024 * 1024 + 1)))],
)
def test_bad_responses_do_not_trigger_notices(monkeypatch, status, payload):
    response = io.BytesIO(payload)
    response.status = status
    response.getheader = lambda name: "gzip"
    client = Mock()
    client.return_value.getresponse.return_value = response
    monkeypatch.setattr("http.client.HTTPSConnection", client)
    assert ar.check_for_updates().update_available is None
    client.return_value.request.assert_called_once()
    client.return_value.close.assert_called_once()


def test_manual_cli_works_in_scripts_and_when_notices_are_disabled(
    fetch, capsys, monkeypatch
):
    monkeypatch.setenv("ARNIO_DISABLE_UPDATE_CHECK", "1")
    assert cli.main(["update-check"]) == 0
    assert "python -m pip install --upgrade arnio" in capsys.readouterr().out
    assert cli.main(["update-check", "--json"]) == 0
    output = capsys.readouterr()
    assert not output.err
    assert json.loads(output.out) == {
        "installed": "2.9.0",
        "latest": "2.10.0",
        "update_available": True,
    }


def test_manual_cli_reports_unreachable_index(fetch, capsys):
    fetch.side_effect = TimeoutError("offline")
    assert cli.main(["update-check"]) == 2
    output = capsys.readouterr()
    assert "Could not determine" in output.err and not output.out
    assert cli.main(["update-check", "--json"]) == 2
    output = capsys.readouterr()
    assert not output.err
    assert json.loads(output.out)["update_available"] is None


@pytest.fixture
def terminal(monkeypatch, tmp_path, capsys):
    for key in ("CI", "ARNIO_DISABLE_UPDATE_CHECK", "PIP_NO_INDEX"):
        monkeypatch.delenv(key, raising=False)
    for key in ("LOCALAPPDATA", "XDG_CACHE_HOME"):
        monkeypatch.setenv(key, str(tmp_path))

    def run(*args, redirected=None, status=0):
        for name in ("stdin", "stdout", "stderr"):
            monkeypatch.setattr(
                getattr(sys, name), "isatty", Mock(return_value=name != redirected)
            )
        monkeypatch.setattr(sys, "argv", ["arnio", *args])
        assert cli.main() == status
        return capsys.readouterr()

    return run


def test_daily_notice_on_stderr_after_a_successful_command(terminal, fetch, tmp_path):
    data = tmp_path / "orders.csv"
    data.write_text("id\n1\n", encoding="utf-8")
    first = terminal("check", str(data))
    assert first.out == "PASS  1 rows\n"
    assert "2.10.0" in first.err and "pip install --upgrade arnio" in first.err
    assert not terminal("info").err
    fetch.assert_called_once()
    marker = tmp_path / "arnio" / "update-check"
    assert marker.read_bytes() == b""
    yesterday = time.time() - 86401
    os.utime(marker, (yesterday, yesterday))
    assert "2.10.0" in terminal("steps").err
    assert fetch.call_count == 2


@pytest.mark.parametrize("key", ["CI", "PIP_NO_INDEX", "ARNIO_DISABLE_UPDATE_CHECK"])
def test_automation_and_opt_out_skip_network_and_disk(
    terminal, fetch, monkeypatch, key, tmp_path
):
    monkeypatch.setenv(key, "1")
    assert not terminal("info").err
    fetch.assert_not_called()
    assert not (tmp_path / "arnio").exists()


@pytest.mark.parametrize("stream", ["stdin", "stdout", "stderr"])
def test_redirected_stream_skips_checks(terminal, fetch, stream):
    assert not terminal("info", redirected=stream).err
    fetch.assert_not_called()


def test_no_automatic_checks_for_structured_output_help_or_library_calls(
    terminal, fetch, tmp_path
):
    data = tmp_path / "orders.csv"
    data.write_text("id\n1\n", encoding="utf-8")
    assert json.loads(terminal("info", "--json").out)["arnio"] == ar.__version__
    assert not terminal("inspect", str(data), "--html").err
    assert not terminal().err
    assert cli.main(["steps"]) == 0
    fetch.assert_not_called()


def test_failed_data_checks_keep_their_exit_code(terminal, fetch, tmp_path):
    data = tmp_path / "duplicates.csv"
    data.write_text("id\n1\n1\n", encoding="utf-8")
    assert not terminal("check", str(data), status=1).err
    fetch.assert_not_called()


def test_offline_checks_are_silent_and_rate_limited(terminal, fetch):
    fetch.side_effect = OSError("offline")
    assert not terminal("info").err
    assert not terminal("steps").err
    fetch.assert_called_once()


def test_read_only_cache_is_silent(terminal, fetch, monkeypatch):
    monkeypatch.setattr(
        _updates, "_claim_daily_check", Mock(side_effect=PermissionError)
    )
    assert not terminal("info").err
    fetch.assert_not_called()


def test_slow_check_cannot_print_after_command_returns(terminal, fetch, monkeypatch):
    release = threading.Event()
    original_join = threading.Thread.join
    workers = []

    def short_wait(thread, timeout):
        workers.append(thread)
        assert thread.daemon and 0 < timeout <= 1
        original_join(thread, timeout=0.01)

    monkeypatch.setattr(threading.Thread, "join", short_wait)
    fetch.side_effect = lambda: (release.wait(timeout=5), index(wheel("2.10.0")))[1]
    try:
        assert not terminal("info").err
    finally:
        release.set()
        for worker in workers:
            original_join(worker, timeout=5)
    fetch.assert_called_once()
