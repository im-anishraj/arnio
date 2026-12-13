"""Inspect the Arnio installation and discover cleaning steps."""

from __future__ import annotations

import argparse
import json
import platform
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING

import pandas as pd

from arnio._version import __version__
from arnio.clean._registry import get_step, list_steps

if TYPE_CHECKING:
    from collections.abc import Sequence


def _show_steps(as_json: bool) -> None:
    names = list_steps()
    if as_json:
        print(json.dumps(names))
        return

    width = max(map(len, names), default=0)
    for name in names:
        doc = get_step(name).__doc__ or ""
        summary = doc.strip().partition("\n")[0]
        print(f"{name:<{width}}  {summary}".rstrip())


def _show_info(as_json: bool) -> None:
    try:
        yaml_version: str | None = version("PyYAML")
    except PackageNotFoundError:
        yaml_version = None

    info = {
        "arnio": __version__,
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "pyyaml": yaml_version,
        "platform": platform.system(),
        "steps": len(list_steps()),
    }
    if as_json:
        print(json.dumps(info))
        return

    print(f"Arnio           {info['arnio']}")
    print(f"Python          {info['python']}")
    print(f"pandas          {info['pandas']}")
    print(f"PyYAML          {info['pyyaml'] or 'not installed'}")
    print(f"Platform        {info['platform']}")
    print(f"Cleaning steps  {info['steps']}")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI. With no arguments, show the available commands."""
    parser = argparse.ArgumentParser(
        prog="arnio",
        description="Inspect Arnio, a Python library for pandas data quality.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="show the Arnio version and exit",
    )
    commands = parser.add_subparsers(dest="command", title="commands")
    steps = commands.add_parser(
        "steps",
        help="list cleaning steps for arnio.clean()",
        description="List registered steps for use with arnio.clean().",
        allow_abbrev=False,
    )
    steps.add_argument("--json", action="store_true", help="print a JSON name list")
    info = commands.add_parser(
        "info",
        help="show package versions and the current platform",
        description="Show versions and step count for this Python environment.",
        allow_abbrev=False,
    )
    info.add_argument("--json", action="store_true", help="print a JSON object")

    args = parser.parse_args(argv)
    if args.command == "steps":
        _show_steps(args.json)
    elif args.command == "info":
        _show_info(args.json)
    else:
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
