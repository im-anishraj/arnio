"""Verify a wheel built from a source distribution against this working tree."""

from __future__ import annotations

import sys
import tarfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

LICENSE_FILES = ("LICENSE", "NOTICE.txt")


def check_metadata(data: bytes) -> str:
    meta = BytesParser().parsebytes(data)
    if meta["Name"] != "arnio" or not meta["Version"]:
        raise ValueError("Unexpected package metadata")
    if meta["License-Expression"] != "Apache-2.0 AND MIT":
        raise ValueError("Incorrect license expression for the distribution")
    if sorted(meta.get_all("License-File", [])) != list(LICENSE_FILES):
        raise ValueError("Both LICENSE and NOTICE.txt must be declared in the metadata")
    return meta["Version"]


def check(directory: Path) -> None:
    root = Path(__file__).resolve().parent.parent
    (wheel,) = directory.glob("*.whl")
    (sdist,) = directory.glob("*.tar.gz")
    licenses = {name: (root / name).read_bytes() for name in LICENSE_FILES}
    package = root / "arnio"
    runtime = {
        f.relative_to(root).as_posix(): f.read_bytes()
        for f in package.rglob("*")
        if f.is_file() and (f.suffix == ".py" or f.name == "py.typed")
    }
    with zipfile.ZipFile(wheel) as built:
        (metadata,) = [n for n in built.namelist() if n.endswith(".dist-info/METADATA")]
        version = check_metadata(built.read(metadata))
        dist_info = metadata.removesuffix("/METADATA")
        for name, data in licenses.items():
            path = f"{dist_info}/licenses/{name}"
            if path not in built.namelist():
                raise ValueError(f"Missing {name} from wheel")
            if built.read(path) != data:
                raise ValueError(f"Wheel license file differs from checkout: {name}")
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
            if top != f"arnio-{version}" or not name or name in files:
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
        required = ("README.md", "pyproject.toml", "tests/test_key_guard.py", "PKG-INFO")
        for name in (*required, *LICENSE_FILES):
            if name not in files:
                raise ValueError(f"Missing {name} from source archive")
        info = archive.extractfile(files["PKG-INFO"])
        if info is None or check_metadata(info.read()) != version:
            raise ValueError("Source archive metadata differs from wheel")
        for name, data in (runtime | licenses).items():
            stream = archive.extractfile(files[name])
            if stream is None or stream.read() != data:
                raise ValueError(f"Source archive differs from checkout: {name}")
    print(f"Verified {len(runtime)} runtime files, LICENSE and NOTICE.txt in both builds.")
    print(f"{wheel.name} {wheel.stat().st_size} bytes")
    print(f"{sdist.name} {sdist.stat().st_size} bytes")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
