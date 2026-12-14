"""Local, shape-checked CSV input and command-line report output."""

from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from arnio._contract import DriftConfig, load_contract
from arnio._diff import DatasetDiff, diff
from arnio._doctor import doctor
from arnio._inspect import Inspection, inspect
from arnio._monitor import guard, learn
from arnio.schema import Bool, Float, Int
from arnio.schema._serde import schema_from_json, schema_from_yaml
from arnio.validate import validate

if TYPE_CHECKING:
    from argparse import Namespace

    from arnio._guard_report import GuardReport
    from arnio.schema import Schema


def _read(path: Path) -> pd.DataFrame:
    # Avoid pandas inference of IDs, null tokens and duplicate column suffixes.
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, strict=True)
        header = next(reader, [])
        if (
            not header
            or len(set(header)) != len(header)
            or not all(c.strip() for c in header)
        ):
            raise ValueError("CSV requires a header with unique, nonblank column names")
        rows = []
        for row in reader:
            if len(row) != len(header):
                raise ValueError(
                    f"Unexpected column count at CSV line {reader.line_num}"
                )
            rows.append([value if value else None for value in row])
    frame: pd.DataFrame = pd.DataFrame(rows, columns=header, dtype="string")
    return frame


def _schema(path: Path) -> Schema:
    data = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        return schema_from_json(data)
    if path.suffix.lower() in (".yaml", ".yml"):
        return schema_from_yaml(data)
    raise ValueError("Use a .json, .yaml or .yml schema")


def _convert(value: Any, rule: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(rule, Bool):
        return {"true": True, "false": False, "1": True, "0": False}.get(
            value.lower(), value
        )
    try:
        return int(value)
    except (ValueError, OverflowError):
        if isinstance(rule, Float):
            try:
                number = float(value)
                # Retain large decimal strings for exact validation.
                if abs(number) < 2**53:
                    return number
            except (ValueError, OverflowError):
                pass
        return value


def _check(frame: pd.DataFrame, path: Path | None, key: str | None) -> dict[str, Any]:
    failures: Counter[str] = Counter()
    warnings: Counter[str] = Counter()
    if frame.empty:
        failures["empty_dataset"] += 1
    if key is not None:
        if key not in frame:
            raise ValueError("The specified key column is missing")
        missing = frame[key].str.strip().fillna("").eq("")
        if missing.any():
            failures["missing_key"] = int(missing.sum())
        repeated = frame[key][~missing].duplicated()
        if repeated.any():
            failures["duplicate_key"] = int(repeated.sum())
    if path is None:
        repeats = int(frame.duplicated().sum())
        if repeats:
            failures["duplicate_rows"] = repeats
    else:
        schema = _schema(path)
        for name, rule in schema.fields.items():
            if name in frame and isinstance(rule, (Bool, Int, Float)):
                frame[name] = pd.Series(
                    [_convert(v, rule) for v in frame[name]], dtype=object
                )
        result = validate(frame, schema, max_errors=None)
        for issue in result.issues:
            # Typed CSV conversions intentionally use object to avoid precision loss.
            if issue.rule == "dtype" and isinstance(
                schema.fields.get(issue.column), (Bool, Int, Float)
            ):
                continue
            target = failures if issue.severity == "error" else warnings
            target[issue.rule] += 1
        if not result.passed and not failures:
            failures["validation"] += 1
    return {
        "passed": not failures,
        "rows": len(frame),
        "errors": dict(failures),
        "warnings": dict(warnings),
    }


def _limits(args: Namespace, defaults: DriftConfig) -> DriftConfig:
    edits: dict[str, Any] = {}
    for name in (
        "max_row_change",
        "max_null_increase",
        "max_mean_change",
        "max_distribution_shift",
    ):
        raw = getattr(args, name)
        if raw is not None:
            edits[name] = None if raw.lower() == "off" else float(raw)
    if args.drift_severity:
        edits["severity"] = args.drift_severity
    return replace(defaults, **edits)


def run_file_command(args: Namespace) -> int:
    data = _read(args.file)
    if args.command == "learn":
        contract = learn(
            data,
            key=args.key,
            immutable=args.immutable,
            impact=args.impact,
            allow_extra=not args.strict,
            allow_removals=args.allow_removals,
            drift=_limits(args, DriftConfig()),
        )
        if args.json:
            print(contract.to_json())
        else:
            target = args.output or args.file.with_suffix(".arnio.json")
            contract.save(target)
            print(f"Learned from {len(data)} rows. Review {target} before use.")
        return 0
    if args.command == "check":
        result = _check(data, args.schema, args.key)
        if args.json:
            print(json.dumps(result))
        else:
            print(f"{'PASS' if result['passed'] else 'FAIL'}  {len(data)} rows")
            for kind in ("errors", "warnings"):
                for rule, count in result[kind].items():
                    print(f"{kind}  {rule}  {count}")
        return 0 if result["passed"] else 1
    code = 0
    report: Inspection | DatasetDiff | GuardReport
    if args.command == "guard":
        policy = load_contract(args.contract)
        report = guard(data, policy, baseline=_read(args.baseline) if args.baseline else None,
                       drift=_limits(args, policy.drift))
        if report.blocked or (args.fail_on_warning and report.requires_review):
            code = 1
    elif args.command == "doctor":
        report = doctor(data, key=args.key)
        if args.fail_on_error and not report.passed:
            code = 1
    elif args.command == "inspect":
        report = inspect(data, key=args.key)
    else:
        report = diff(data, _read(args.after), key=args.key)
        if args.fail_on_change and not report.is_identical:
            code = 1
    if args.html is not None:
        if args.html == "-":
            print(report.to_html())
        else:
            # Exclusive creation also protects aliases and symlinks to input files.
            with Path(args.html).open("x", encoding="utf-8") as out:
                out.write(report.to_html())
    else:
        print(report.to_json() if args.json else report.report())
    return code
