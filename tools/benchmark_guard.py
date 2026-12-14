"""Reproducible Guard timings for typed DataFrames and the installed CSV CLI."""

from __future__ import annotations

import argparse
import gc
import json
import platform
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import pandas as pd

import arnio as ar


def fixture(n):
    rng = np.random.default_rng(260)
    earlier = pd.DataFrame(
        {
            "order_id": np.arange(n),
            "customer_id": rng.integers(1, 10001, n),
            "amount": rng.integers(1, 50000, n),
            "status": pd.Categorical(rng.choice(["open", "paid", "closed"], size=n)),
        }
    )
    current = earlier.iloc[rng.permutation(n)].reset_index(drop=True)
    changed = current.copy()
    changed.loc[::1000, "customer_id"] += 10001
    shifted = current.assign(amount=current.amount * 2)
    return earlier, current, changed, shifted


def run(n, repeat, csv):
    earlier, current, changed, shifted = fixture(n)
    options = dict(key="order_id", immutable=["customer_id"], impact="amount")
    policy = ar.learn(earlier, **options)
    aggregate = ar.learn(earlier, key="order_id")
    total = int(current.amount.iloc[::1000].sum())
    samples = {}

    def measure(label, fn, verify):
        times = []
        for i in range(repeat + 1):
            gc.collect()
            start = perf_counter_ns()
            result = fn()
            elapsed = (perf_counter_ns() - start) / 1e6
            if not verify(result):
                raise RuntimeError(f"Unexpected result in {label}")
            if i:
                times.append(elapsed)
        samples[label] = {"median_ms": statistics.median(times), "samples_ms": times}
        print(f"{n:>9,}  {label:<24} {statistics.median(times):9.2f} ms", flush=True)

    measure("learn", lambda: ar.learn(earlier, **options), lambda c: c == policy)
    measure(
        "aggregate", lambda: ar.guard(current, aggregate), lambda r: r.status == "PASS"
    )
    measure(
        "drift",
        lambda: ar.guard(shifted, aggregate),
        lambda r: (
            r.requires_review
            and {f.rule for f in r.findings} == {"mean_change", "distribution_shift"}
        ),
    )
    measure(
        "shuffled",
        lambda: ar.guard(current, policy, baseline=earlier),
        lambda r: r.status == "PASS" and r.changed == r.added == r.removed == 0,
    )
    measure(
        "reassigned",
        lambda: ar.guard(changed, policy, baseline=earlier),
        lambda r: (
            r.blocked and r.changed == (n + 999) // 1000 and r.impact_total == total
        ),
    )
    if csv:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            earlier.to_csv(root / "before.csv", index=False)
            changed.to_csv(root / "after.csv", index=False)
            cmd = [sys.executable, "-I", "-m", "arnio"]
            subprocess.run(
                [
                    *cmd,
                    "learn",
                    "before.csv",
                    "--key",
                    "order_id",
                    "--immutable",
                    "customer_id",
                    "--impact",
                    "amount",
                ],
                check=True,
                capture_output=True,
                cwd=root,
            )

            def cli():
                result = subprocess.run(
                    [
                        *cmd,
                        "guard",
                        "after.csv",
                        "--contract",
                        "before.arnio.json",
                        "--baseline",
                        "before.csv",
                        "--json",
                    ],
                    check=False,
                    capture_output=True,
                    cwd=root,
                )
                if result.returncode != 1:
                    raise RuntimeError(result.stderr.decode())
                return json.loads(result.stdout)

            measure(
                "csv_cli_reassigned",
                cli,
                lambda r: (
                    r["status"] == "BLOCKED"
                    and r["changed"] == (n + 999) // 1000
                    and r["impact_total"] == str(total)
                ),
            )
    return {
        "rows": n,
        "contract_bytes": len(policy.to_json().encode()),
        "results": samples,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, nargs="+", default=[100000, 1000000])
    parser.add_argument("--repeat", type=int, default=7)
    parser.add_argument(
        "--csv",
        action="store_true",
        help="Include CLI startup, reading two CSVs, matching and JSON",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.repeat < 1 or min(args.rows) < 100:
        parser.error("Use at least 100 rows and one repeat")
    report = {
        "arnio": ar.__version__,
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "trials": [run(n, args.repeat, args.csv) for n in args.rows],
    }
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
