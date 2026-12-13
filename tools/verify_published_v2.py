"""Compare the public 2.0.0 release with a clean, reviewed V2 source tree.

Only read files in the archives. Never extract or run the source distribution.
A byte match establishes runtime equivalence, not build provenance.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tarfile
import zipfile
from pathlib import Path
from urllib.request import urlopen

WHEEL = "arnio-2.0.0-py3-none-any.whl"
SDIST = "arnio-2.0.0.tar.gz"
# SHA-256 digests from https://pypi.org/project/arnio/2.0.0/#files
DIGESTS = {
    WHEEL: "733a00015b7c65cc0bf26b546a3cc463bb2b8097795c763edb16db07da7ed766",
    SDIST: "cc509758b7b90f431ffe14622b13bccb0f2a1a83e50f7ab1c318f08014800938",
}


def download(destination: Path) -> None:
    with urlopen("https://pypi.org/pypi/arnio/2.0.0/json", timeout=30) as response:
        urls = {entry["filename"]: entry["url"] for entry in json.load(response)["urls"]}
    destination.mkdir(parents=True, exist_ok=True)
    for name, digest in DIGESTS.items():
        url = urls[name]
        if not url.startswith("https://files.pythonhosted.org/packages/"):
            raise ValueError("Unexpected file host")
        with urlopen(url, timeout=90) as response:
            data = response.read(50_000_001)
        if len(data) > 50_000_000 or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Size or digest mismatch for {name}")
        with (destination / name).open("xb") as file:
            file.write(data)
        print(f"Verified SHA-256 for {name} ({len(data):,} bytes)")


def compare(reference: Path, destination: Path) -> None:
    expected = {
        f.relative_to(reference).as_posix(): f.read_bytes()
        for f in (reference / "arnio").rglob("*")
        if f.is_file() and (f.suffix == ".py" or f.name == "py.typed")
    }
    if "arnio/adapt/_pandas.py" not in expected:
        raise ValueError("Expected the V2 reference checkout")

    wheel: dict[str, bytes] = {}
    with zipfile.ZipFile(destination / WHEEL) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if name.startswith("arnio-2.0.0.dist-info/"):
                continue
            if name in wheel or name not in expected:
                raise ValueError(f"Unexpected wheel file {name}")
            wheel[name] = archive.read(info)

    source: dict[str, bytes] = {}
    with tarfile.open(destination / SDIST, "r:gz") as files:
        for member in files:
            if member.isdir() or not member.name.startswith("arnio-2.0.0/arnio/"):
                continue
            name = member.name.split("/", 1)[1]
            if name in source or not member.isfile():
                raise ValueError(f"Unexpected source member {name}")
            stream = files.extractfile(member)
            if stream is None:
                raise ValueError(f"Cannot read {name}")
            source[name] = stream.read()

    mismatch = False
    for label, actual in (("wheel", wheel), ("source archive", source)):
        different = sorted(
            p for p in expected.keys() | actual.keys() if expected.get(p) != actual.get(p)
        )
        print(f"{label}: {len(actual)} files, {len(different)} differences from checkout")
        for path in different:
            print(f"  {path}")
        mismatch |= bool(different)
    if mismatch:
        raise SystemExit("Release source reconciliation required before installing the wheel")


if __name__ == "__main__":
    output = Path(sys.argv[2])
    download(output)
    compare(Path(sys.argv[1]), output)
