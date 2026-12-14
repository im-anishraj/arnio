"""Check CSV files, generate reports and discover Arnio commands."""

from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from arnio._version import __version__
from arnio.clean._registry import get_step, list_steps
from arnio.exceptions import ArnioError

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
        description="Check, inspect and compare CSV data with Arnio.",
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
    updates = commands.add_parser(
        "update-check",
        help="check PyPI for a compatible Arnio release",
        description="Check PyPI for a stable Arnio update without installing it.",
        allow_abbrev=False,
    )
    updates.add_argument("--json", action="store_true", help="print a JSON object")
    demo = commands.add_parser(
        "demo",
        help="try Data Doctor and catch a wrong-customer join with sample orders",
        description="Run an offline demonstration using three fictional orders.",
        allow_abbrev=False,
    )
    demo.add_argument("--no-input", action="store_true", help="skip the interactive question")
    demo.add_argument("--json", action="store_true", help="print the demo results as JSON")

    for command, description in [
        ("learn", "Learn a reviewable data contract from an approved CSV."),
        ("guard", "Enforce a data contract and check for drift."),
        ("check", "Fail on empty data, duplicate rows or schema violations."),
        ("doctor", "Diagnose CSV quality, estimate memory savings and suggest fixes."),
        ("inspect", "Rank CSV quality issues and show review suggestions."),
        ("diff", "Compare two CSV files by a unique key."),
    ]:
        sub = commands.add_parser(command, help=description, description=description,
                                  allow_abbrev=False)
        sub.add_argument("file", type=Path, help="UTF-8 CSV with a header")
        if command != "guard":
            sub.add_argument("--key", required=command == "diff", help="Unique identifier column")
        if command in ("guard", "learn"):
            for flag, metric in (
                ("row-change", "relative row count change"),
                ("null-increase", "increase in missing fraction"),
                ("mean-change", "relative mean change"),
                ("distribution-shift", "total variation distance"),
            ):
                sub.add_argument("--max-" + flag, metavar="LIMIT",
                                 help=f"Limit for {metric}, e.g. 0.10 or off")
            sub.add_argument("--drift-severity", choices=["warning", "error"],
                             help="Treat drift as a warning or a blocking error")
            if command == "guard":
                sub.epilog = ("Drift options override this run only. Exit codes are 0 for pass or review, "
                              "1 for blocked or warnings with --fail-on-warning, and 2 for invalid input.")
            else:
                sub.epilog = ("Start with approved data. Use --key when protecting immutable fields. "
                              "Review the contract before running arnio guard.")
        output = sub.add_mutually_exclusive_group()
        output.add_argument("--json", action="store_true", help="Return JSON")
        if command == "learn":
            output.add_argument("-o", "--output", type=Path,
                                help="New JSON or YAML contract (default <input>.arnio.json)")
            sub.add_argument("--immutable", action="append", default=[], metavar="COLUMN",
                             help="Protect a field across matched records. Repeat for more fields")
            sub.add_argument("--impact", metavar="COLUMN", help="Total the affected baseline amounts")
            sub.add_argument("--strict", action="store_true", help="Reject unexpected columns")
            sub.add_argument("--allow-removals", action="store_true", help="Permit missing baseline keys")
        elif command == "check":
            sub.add_argument("--schema", type=Path, help="Validate against an Arnio JSON or YAML schema instead of checking duplicate rows")
        else:
            output.add_argument("--html", nargs="?", const="-", metavar="OUTPUT",
                                help="Write a new HTML file or print HTML to stdout")
        if command == "guard":
            sub.add_argument("--contract", type=Path, required=True, help="Approved JSON or YAML contract")
            sub.add_argument("--baseline", type=Path, help="Trusted earlier CSV, required for immutable fields")
            sub.add_argument("--fail-on-warning", action="store_true", help="Also exit 1 for warnings")
        if command == "doctor":
            sub.add_argument("--fail-on-error", action="store_true", help="Return 1 if the report contains errors")
        if command == "diff":
            sub.add_argument("after", type=Path, help="New CSV file")
            sub.add_argument("--fail-on-change", action="store_true", help="Return 1 for changes")

    args = parser.parse_args(argv)
    if args.command == "demo":
        from arnio._demo import run_demo

        run_demo(as_json=args.json, no_input=args.no_input or argv is not None)
        return 0

    if args.command == "update-check":
        from dataclasses import asdict

        from arnio._updates import check_for_updates

        result = check_for_updates()
        if args.json:
            print(json.dumps(asdict(result)))
        else:
            print(result, file=sys.stderr if result.latest is None else sys.stdout)
        return 2 if result.latest is None else 0

    if args.command == "steps":
        _show_steps(args.json)
    elif args.command == "info":
        _show_info(args.json)
    elif args.command in ("check", "inspect", "doctor", "diff", "learn", "guard"):
        from arnio._files import run_file_command

        try:
            status = run_file_command(args)
        except (OSError, csv.Error, ArnioError, ImportError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
            print(f"arnio {args.command}: {exc}", file=sys.stderr)
            return 2
        if status or args.command in ("learn", "guard"):
            return status
    else:
        parser.print_help()
        return 0

    if argv is None and not args.json and getattr(args, "html", None) is None:
        from arnio._updates import notify_if_outdated

        notify_if_outdated()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
