"""Verify a wheel built from a source distribution against this working tree."""

from __future__ import annotations

import sys
import tarfile
import zipfile
from email.parser import BytesParser
from pathlib import Path


def check(directory: Path) -> None:
    root = Path(__file__).resolve().parent.parent
    (wheel,) = directory.glob("*.whl")
    (sdist,) = directory.glob("*.tar.gz")
    package = root / "arnio"
    runtime = {
        f.relative_to(root).as_posix(): f.read_bytes()
        for f in package.rglob("*")
        if f.is_file() and (f.suffix == ".py" or f.name == "py.typed")
    }
    with zipfile.ZipFile(wheel) as built:
        (metadata,) = [n for n in built.namelist() if n.endswith(".dist-info/METADATA")]
        meta = BytesParser().parsebytes(built.read(metadata))
        if meta["Name"] != "arnio" or not meta["Version"]:
            raise ValueError("Unexpected package metadata")
        if not wheel.name.endswith("-py3-none-any.whl"):
            raise ValueError("The pandas implementation should produce a universal wheel")
        packaged = {n for n in built.namelist() if n.startswith("arnio/")}
        if packaged != runtime.keys():
            raise ValueError(f"Wheel file mismatch: {packaged ^ runtime.keys()}")
        for name, data in runtime.items():
            if built.read(name) != data:
                raise ValueError(f"Wheel differs from source: {name}")
    with tarfile.open(sdist, "r:gz") as archive:
        files = {}
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile():
                raise ValueError(f"Unexpected archive member: {member.name}")
            top, _, name = member.name.partition("/")
            if top != f"arnio-{meta['Version']}" or not name or name in files:
                raise ValueError(f"Unexpected archive path: {member.name}")
            if name.endswith((".whl", ".csv", ".pyc")) or name.startswith((".qa_artifacts/", "scratch/")):
                raise ValueError(f"Development artifact shipped: {name}")
            files[name] = member
        # Only the library tests can run from the source archive alone.
        tests = root / "tests"
        expected = {
            path.relative_to(root).as_posix()
            for path in tests.rglob("*.py")
            if tests / "website" not in path.parents
        }
        packaged = {name for name in files if name.startswith("tests/")}
        if packaged != expected:
            raise ValueError(f"Source archive test mismatch: {packaged ^ expected}")
        for name, data in runtime.items():
            stream = archive.extractfile(files[name])
            if stream is None or stream.read() != data:
                raise ValueError(f"Source archive differs from checkout: {name}")
        for required in ("README.md", "pyproject.toml", "LICENSE", "tests/test_key_guard.py"):
            if required not in files:
                raise ValueError(f"Missing {required} from source archive")
    print(f"Verified {len(runtime)} runtime files in both builds.")
    print(f"{wheel.name} {wheel.stat().st_size} bytes")
    print(f"{sdist.name} {sdist.stat().st_size} bytes")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
