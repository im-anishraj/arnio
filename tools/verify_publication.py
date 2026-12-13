"""Verify the SHA-256 digests of both release files using PyPI's version API."""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen


def verify(version: str, directory: Path) -> None:
    if not re.fullmatch(r"2\.\d+\.\d+", version):
        raise ValueError("Expected a stable 2.x version")
    paths = [directory / f"arnio-{version}{suffix}" for suffix in (".tar.gz", "-py3-none-any.whl")]
    expected = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    for attempt in range(12):
        try:
            with urlopen(f"https://pypi.org/pypi/arnio/{version}/json", timeout=20) as response:
                release = json.load(response)
        except HTTPError as error:
            if error.code != 404:
                raise
        else:
            remote = {item["filename"]: item["digests"]["sha256"] for item in release["urls"]}
            if any(expected.get(name) != digest for name, digest in remote.items()):
                raise ValueError("Public files differ from the tested artifacts")
            if remote == expected:
                print(f"Verified wheel and source distribution for arnio {version}")
                return
        if attempt < 11:
            time.sleep(10)
    raise TimeoutError("Both files did not appear on PyPI within the verification window")


if __name__ == "__main__":
    verify(sys.argv[1], Path(sys.argv[2]))
