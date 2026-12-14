"""On-demand PyPI checks and rate-limited notices for the interactive CLI."""

from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from arnio._version import __version__

if TYPE_CHECKING:
    from packaging.version import Version


@dataclass(frozen=True)
class UpdateInfo:
    """Stable release status. A failed check leaves latest and update_available unset."""

    installed: str
    latest: str | None
    update_available: bool | None

    def __str__(self) -> str:
        if self.latest is None:
            return f"Could not determine the latest compatible Arnio release on PyPI (installed {self.installed})."
        if self.update_available:
            return (
                f"Arnio {self.latest} is available (installed {self.installed}). "
                "Run python -m pip install --upgrade arnio"
            )
        return f"Arnio {self.installed} is up to date."


def _fetch_index() -> bytes:
    import gzip
    from http.client import HTTPSConnection

    # Only the public project path is requested. Never follow a redirect.
    connection = HTTPSConnection("pypi.org", timeout=4)
    try:
        connection.request(
            "GET",
            "/simple/arnio/",
            headers={
                "Accept": "application/vnd.pypi.simple.v1+json",
                "Accept-Encoding": "gzip",
            },
        )
        with connection.getresponse() as response:
            if response.status != 200:
                raise OSError("PyPI index unavailable")
            limit = 4 * 1024 * 1024
            if response.getheader("Content-Encoding") == "gzip":
                with gzip.GzipFile(fileobj=response) as stream:
                    data = stream.read(limit + 1)
            else:
                data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("PyPI index exceeds size limit")
            return data
    finally:
        connection.close()


def _latest_release(data: bytes) -> Version | None:
    import json
    import platform

    from packaging.specifiers import SpecifierSet
    from packaging.tags import sys_tags
    from packaging.utils import parse_sdist_filename, parse_wheel_filename
    from packaging.version import Version

    index = json.loads(data)
    if not isinstance(index, dict) or index.get("name") != "arnio":
        return None

    python = Version(platform.python_version())
    supported = set(sys_tags())
    latest = None
    for file in index.get("files", []):
        if not isinstance(file, dict) or file.get("yanked", False) is not False:
            continue
        filename = file.get("filename")
        requires = file.get("requires-python")
        if not isinstance(filename, str) or not isinstance(requires, (str, type(None))):
            continue
        try:
            if filename.endswith(".whl"):
                name, version, _, tags = parse_wheel_filename(filename)
                if tags.isdisjoint(supported):
                    continue
            else:
                name, version = parse_sdist_filename(filename)
            if name != "arnio" or version.is_prerelease or version.local:
                continue
            if requires and python not in SpecifierSet(requires):
                continue
        except ValueError:
            continue
        if latest is None or version > latest:
            latest = version
    return latest


def check_for_updates() -> UpdateInfo:
    """Query PyPI now for a stable release compatible with this Python environment.

    Print the result for upgrade instructions, or inspect its update_available
    attribute. None means the check was inconclusive. Nothing is installed.
    """
    import zlib
    from http.client import HTTPException

    from packaging.version import Version

    unknown = UpdateInfo(__version__, None, None)
    try:
        installed = Version(__version__)
        latest = _latest_release(_fetch_index())
    except (OSError, HTTPException, EOFError, zlib.error, ValueError, TypeError):
        return unknown
    if latest is None:
        return unknown
    return UpdateInfo(__version__, str(latest), latest > installed)


def _claim_daily_check() -> bool:
    """Reserve today's attempt before network I/O, including when offline."""
    base = os.environ.get("LOCALAPPDATA" if os.name == "nt" else "XDG_CACHE_HOME")
    cache = Path(base) if base and Path(base).is_absolute() else Path.home() / ".cache"
    marker = cache / "arnio" / "update-check"
    marker.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        age = time.time() - marker.stat().st_mtime
    except FileNotFoundError:
        pass
    else:
        if 0 <= age < 86400:
            return False
        marker.unlink()
    marker.touch(mode=0o600, exist_ok=False)
    return True


def notify_if_outdated() -> None:
    """Best effort only. Never let the network hold up a command indefinitely."""
    from threading import Thread

    if any(
        os.environ.get(key)
        for key in ("CI", "PIP_NO_INDEX", "ARNIO_DISABLE_UPDATE_CHECK")
    ):
        return
    try:
        if not all(s and s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
            return
        if not _claim_daily_check():
            return
        results: list[UpdateInfo] = []
        worker = Thread(target=lambda: results.append(check_for_updates()), daemon=True)
        worker.start()
        worker.join(timeout=1.0)
        if results and results[0].update_available:
            print(results[0], file=sys.stderr)
    except (OSError, RuntimeError, ValueError):
        # Read-only caches and unavailable terminals must not affect exit codes.
        return
