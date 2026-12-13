"""Measure equivalent cleaning results separately from the cost of previewing.

Run on Linux with Arnio, pandas and Polars installed. Each timed trial starts
in a fresh process. Imports, input construction, assertions and reporting are
outside the timer. Peak RSS includes imports, the input and its construction.
"""

from __future__ import annotations

import argparse
import gc
import json
import platform
import statistics
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from time import perf_counter


def values(i: int) -> tuple[str, int]:
    # In each 100 rows, IDs 0 and 1 collide on lowercasing, and 2 and 3
    # already match. Exactly 20 identifiers change at each of the two edits.
    key = i - 1 if i % 100 in (1, 3) else i
    code = f"c{key:08d}"
    return (f" {code.upper()} " if i % 5 == 0 else code, (key * 67) % 10007)


def make_frame(method: str, rows: int):
    ids = []
    amounts = []
    for i in range(rows):
        key, amount = values(i)
        ids.append(key)
        amounts.append(amount)
    if method == "polars":
        import polars as pl

        return pl.DataFrame({"id": ids, "amount": amounts})
    import pandas as pd

    return pd.DataFrame({"id": pd.array(ids, dtype="string[python]"), "amount": amounts})


def wide_trial(method: str, rows: int) -> None:
    """Trace a selective null filter across 32 columns with repeated row labels."""
    import resource

    import numpy as np
    import pandas as pd

    if method != "wide-pandas":
        import arnio as ar

    seq = np.arange(rows)
    ids = [f" C{i:08d} " if i % 5 == 0 else f"C{i:08d}" for i in range(rows)]
    data = {"id": pd.array(ids, dtype="string[python]")}
    for j in range(31):
        values = pd.array(seq + j, dtype="Int64")
        values[(seq + 3 * j) % 10 < 5] = pd.NA
        data[f"m{j}"] = values
    table = pd.DataFrame(data, index=seq // 2)
    del data, ids, values
    steps = [
        ("strip_whitespace", {"columns": ["id"]}),
        ("fill_nulls", {"column": "m1", "value": -1}),
        ("drop_nulls", {"columns": ["m0"]}),
    ]
    gc.collect()
    start = perf_counter()
    if method == "wide-pandas":
        result = table.copy()
        result["id"] = result["id"].str.strip()
        result["m1"] = result["m1"].fillna(-1)
        result = result.dropna(subset=["m0"]).reset_index(drop=True)
    elif method == "wide-arnio":
        result = ar.clean(table, steps)
    elif method == "wide-preview":
        plan = ar.preview(table, steps, key="id")
    else:
        raise ValueError(method)
    elapsed = 1000 * (perf_counter() - start)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    # Derive expected values from the row number, independently of all three
    # implementations. Confirmation and validation are outside the timer.
    keep = seq % 10 >= 5
    if method == "wide-preview":
        assert plan.summary()["recommendation"] == "REVIEW"
        assert not plan.collisions
        assert [step.cell_edits for step in plan.steps] == [rows // 5, rows // 2, 0]
        assert plan.removed_positions == tuple(seq[~keep].tolist())
        assert plan.steps[2].index_reset
        result = plan.apply(table, confirm=True)
    retained = seq[keep]
    expected = {"id": pd.array([f"C{i:08d}" for i in retained], dtype="string[python]")}
    for j in range(31):
        column = pd.array(retained + j, dtype="Int64")
        # For a row i, m_j is missing on the first five residues after a 3*j shift.
        missing = np.isin(retained % 10, (np.arange(5) - 3 * j) % 10)
        column[missing] = -1 if j == 1 else pd.NA
        expected[f"m{j}"] = column
    pd.testing.assert_frame_equal(result, pd.DataFrame(expected), check_exact=True)
    print(json.dumps({"ms": round(elapsed, 3), "peak_mib": round(peak, 2)}))


def trial(method: str, rows: int, reference: str | None) -> None:
    import resource

    if method == "baseline":
        if not reference or not (Path(reference) / "arnio/clean/_preview.py").is_file():
            raise ValueError("Expected a checkout of the original preview implementation")
        sys.path.insert(0, str(Path(reference).resolve()))
    if method in {"arnio", "preview", "baseline"}:
        import arnio as ar
    elif method == "polars":
        import polars as pl

    table = make_frame(method, rows)
    steps = ["strip_whitespace", "normalize_case", "drop_duplicates"]
    gc.collect()
    start = perf_counter()
    if method == "pandas":
        result = table.copy()
        result["id"] = result["id"].str.strip().str.lower()
        result = result.drop_duplicates(ignore_index=True)
    elif method == "polars":
        result = table.with_columns(
            pl.col("id").str.strip_chars().str.to_lowercase()
        ).unique(keep="first", maintain_order=True)
    elif method == "arnio":
        result = ar.clean(table, steps)
    else:
        result = ar.preview(table, steps, key="id")
    elapsed = 1000 * (perf_counter() - start)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    if method in {"preview", "baseline"}:
        assert result.blocked
        assert [s.cell_edits for s in result.steps] == [rows // 5, rows // 5, 0]
        assert result.steps[1].new_duplicates == tuple(range(1, rows, 100))
        assert result.removed_positions == tuple(
            i for i in range(rows) if i % 100 in (1, 3)
        )
        assert [event.positions for event in result.collisions] == [
            (i, i + 1) for i in range(0, rows, 100)
        ]
    else:
        if method == "polars":
            actual = result.iter_rows()
        else:
            actual = result.itertuples(index=False, name=None)
        expected = (
            (f"c{i:08d}", i * 67 % 10007)
            for i in range(rows) if i % 100 not in (1, 3)
        )
        for observed, wanted in zip(actual, expected, strict=True):
            assert observed == wanted, (observed, wanted)
    print(json.dumps({"ms": round(elapsed, 3), "peak_mib": round(peak, 2)}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1000, 100000])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--reference", help="Optional local checkout of a baseline preview")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--wide-rows", type=int,
        help="Rows for the 32-column trial (default: largest size up to 100000, 0 skips)",
    )
    parser.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "linux" or not __debug__:
        parser.error("Run under Linux with Python assertions enabled")
    if args.worker:
        method, count = args.worker
        if method.startswith("wide-"):
            wide_trial(method, int(count))
        else:
            trial(method, int(count), args.reference)
        return
    if args.repeats < 1 or any(n < 100 or n % 100 for n in args.sizes):
        parser.error("Use positive repeats and row counts divisible by 100")
    wide_rows = min(max(args.sizes), 100_000) if args.wide_rows is None else args.wide_rows
    if wide_rows < 0 or wide_rows % 100:
        parser.error("Use zero or a positive multiple of 100 for --wide-rows")
    versions = {name: version(name) for name in ("pandas", "polars", "arnio")}
    versions["python"] = platform.python_version()
    print("Versions", versions, flush=True)
    methods = ["pandas", "polars", "arnio", "preview"]
    if args.reference:
        methods.append("baseline")
    workloads = [(n, methods) for n in args.sizes]
    if wide_rows:
        workloads.append((wide_rows, ["wide-pandas", "wide-arnio", "wide-preview"]))
    output = []
    for n, methods in workloads:
        runs = {method: [] for method in methods}
        for repeat in range(args.repeats):
            # Rotate first position so one method does not always run first.
            offset = repeat % len(methods)
            for method in methods[offset:] + methods[:offset]:
                cmd = [sys.executable, "-I", __file__, "--worker", method, str(n)]
                if method == "baseline":
                    cmd.extend(["--reference", args.reference])
                runs[method].append(json.loads(subprocess.check_output(cmd, text=True)))
        for method, samples in runs.items():
            row = {
                "method": method,
                "rows": n,
                "median_ms": statistics.median(s["ms"] for s in samples),
                "median_peak_mib": statistics.median(s["peak_mib"] for s in samples),
                "samples": samples,
            }
            output.append(row)
            print("RESULT", json.dumps(row), flush=True)
    if args.output:
        args.output.write_text(
            json.dumps({"versions": versions, "results": output}, indent=2) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
