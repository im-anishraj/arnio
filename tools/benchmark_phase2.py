"""Compare installed Arnio and pandas in fresh processes. See docs/performance.md."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
from pathlib import Path
from time import perf_counter_ns

CASES = (
    "text-repeated",
    "text-unique",
    "object-repeated",
    "arrow-repeated",
    "arrow-unique",
    "clean-dedup",
    "numeric",
    "forecast",
    "forecast-sparse",
    "forecast-expansion",
    "join",
    "dedup",
)


def peak_mib():
    if sys.platform == "win32":
        import psutil

        return psutil.Process().memory_info().peak_wset / 2**20
    import resource

    divisor = 2**20 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor


def workload(case, n, ar):
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(20261214)
    if case == "numeric":
        frame = pd.DataFrame({"price": rng.random(n), "qty": rng.integers(0, 101, n)})
        schema = ar.Schema(
            {
                "price": ar.Float(min=0, max=1, nullable=False),
                "qty": ar.Int(min=0, max=100, nullable=False),
            }
        )

        def check():
            return bool(
                frame.price.between(0, 1).all() and frame.qty.between(0, 100).all()
            )

        def reduce():
            # A NaN propagates to the extrema and fails the bound.
            return bool(
                frame.price.min(skipna=False) >= 0
                and frame.price.max(skipna=False) <= 1
                and frame.qty.min(skipna=False) >= 0
                and frame.qty.max(skipna=False) <= 100
            )

        return {
            "pandas": check,
            "alternative": reduce,
            "arnio": lambda: ar.validate(frame, schema, max_errors=0).passed,
        }, frame

    if case.startswith("forecast") or case == "join":
        taxi = os.getenv("ARNIO_BENCH_TAXI_DIR")
        if taxi:
            source = Path(taxi)
            trips = pd.read_parquet(
                source / "yellow_tripdata_2024-01.parquet",
                columns=["PULocationID", "total_amount"],
            )
            cents = trips.total_amount * 100
            if len(trips) != n or not np.allclose(
                cents, cents.round(), rtol=0, atol=1e-5
            ):
                raise ValueError("Check taxi fixture size and currency precision")
            left = pd.DataFrame(
                {
                    "id": trips.PULocationID.astype("int64"),
                    "cents": cents.round().astype("int64"),
                }
            )
            zones = pd.read_csv(source / "taxi_zone_lookup.csv", keep_default_na=False)
            right = pd.DataFrame({"id": zones.LocationID, "zone": zones.Borough})
            del trips, cents, zones
        else:
            ids = np.arange(256, dtype=np.int64)
            if case == "forecast-sparse":
                ids = 2**54 + 100003 * np.arange(max(256, n // 4), dtype=np.int64)
            left = pd.DataFrame(
                {"id": rng.choice(ids, n), "cents": rng.integers(-200, 10000, n)}
            )
            keys = np.repeat(ids, 4) if case == "forecast-expansion" else ids
            right = pd.DataFrame({"id": keys, "zone": np.arange(len(keys)) % 11})

        def plan():
            return ar.preview_merge(
                left,
                right,
                on="id",
                how="left",
                protect=["cents"],
                validate="m:1",
                max_rows=n,
            )

        if case == "join":

            def merge():
                out = left.merge(right, on="id", how="left", validate="m:1")
                if len(out) > n or out.cents.sum() != left.cents.sum():
                    raise ValueError("Violation")
                return out

            def lookup():
                zones = right.set_index("id").zone
                if not zones.index.is_unique:
                    raise ValueError("Duplicate zone")
                out = left.assign(zone=left.id.map(zones))
                if len(out) > n or out.cents.sum() != left.cents.sum():
                    raise ValueError("Violation")
                return out

            return {
                "pandas": merge,
                "alternative": lookup,
                "arnio": lambda: plan().apply(left, right, confirm=True),
            }, left

        def forecast():
            p = plan()
            total = p.totals["cents"]
            return (
                p.expected_rows,
                p.expanded_rows,
                p.many_to_many_keys,
                p.unmatched_left,
                p.unmatched_right,
                total.before,
                total.after,
                p.blocked,
            )

        def counts():
            # No joined table. This fixture uses non-null int64 keys and
            # bounded cents, so pandas sums and products cannot overflow.
            a = left.id.value_counts(sort=False)
            b = right.id.value_counts(sort=False)
            missing_a = tuple(np.flatnonzero(~left.id.isin(b.index)).tolist())
            missing_b = tuple(np.flatnonzero(~right.id.isin(a.index)).tolist())
            multiplicity = b.reindex(a.index, fill_value=0)
            many = int(((a > 1) & (multiplicity > 1)).sum())
            expected = int((a * multiplicity.clip(lower=1)).sum())
            before = int(left.cents.sum())
            after = before
            if expected > n:
                weights = left.id.map(b).fillna(0).astype("int64").clip(lower=1)
                after = int((left.cents * weights).sum())
            return (
                expected,
                expected - n,
                many,
                missing_a,
                missing_b,
                before,
                after,
                bool(expected > n or before != after or (b > 1).any()),
            )

        return {"pandas": counts, "arnio": forecast}, left

    if case == "dedup":
        data = pd.DataFrame(
            {"id": rng.integers(0, n // 2, n), "qty": rng.integers(0, 3, n)}
        )
        return {
            "pandas": lambda: data.drop_duplicates(ignore_index=True),
            "arnio": lambda: ar.clean(data, ["drop_duplicates"]),
        }, data

    dtype = (
        "string[pyarrow]"
        if case.startswith("arrow")
        else "object"
        if case.startswith("object")
        else "string[python]"
    )
    unique = case.endswith("unique")
    vocab = np.array(
        [f"  Store-{i:08d} " for i in range(n if unique else 128)], dtype=object
    )
    values = vocab if unique else rng.choice(vocab, n)
    if dtype != "object":
        values[::31] = None
    frame = pd.DataFrame(
        {"label": pd.Series(values, dtype=dtype), "qty": rng.integers(0, 200, n)}
    )
    steps = ["strip_whitespace", "normalize_case"]
    if case == "clean-dedup":
        steps.append("drop_duplicates")

    def finish(labels):
        result = frame.assign(label=labels)
        return (
            result.drop_duplicates(ignore_index=True)
            if case == "clean-dedup"
            else result
        )

    def strings():
        return finish(frame.label.str.strip().str.lower())

    def alternative():
        if unique:
            # A single-pass Python transform instead of two string operations.
            return finish(
                frame.label.map(lambda s: s.strip().lower(), na_action="ignore").astype(
                    frame.label.dtype
                )
            )
        codes, keys = frame.label.factorize()
        transformed = pd.Series(keys, dtype=frame.label.dtype).str.strip().str.lower()
        return finish(
            pd.Series(
                transformed.array.take(codes, allow_fill=True), dtype=frame.label.dtype
            )
        )

    return {
        "pandas": strings,
        "alternative": alternative,
        "arnio": lambda: ar.clean(frame, steps),
    }, frame


def trial(case, rows, method, repeats, reference):
    if method == "released":
        sys.path.insert(0, str(reference))
    import pandas as pd

    import arnio as ar

    if method == "released" and not Path(ar.__file__).resolve().is_relative_to(
        reference
    ):
        raise RuntimeError("Failed to import reference build")
    methods, frame = workload(case, rows, ar)
    fn = methods["arnio" if method == "released" else method]
    peak_mib()
    gc.collect()
    result = fn()
    del result
    samples = []
    for _ in range(repeats):
        gc.collect()
        t = perf_counter_ns()
        result = fn()
        samples.append((perf_counter_ns() - t) / 1e6)
        del result
    peak = peak_mib()
    # A fresh fixture prevents input mutation from making the reference match.
    checks, original = workload(case, rows, ar)
    actual, expected = fn(), checks["pandas"]()
    pd.testing.assert_frame_equal(frame, original, check_exact=True)
    if isinstance(expected, pd.DataFrame):
        pd.testing.assert_frame_equal(actual, expected, check_exact=True)
    elif expected != actual:
        raise AssertionError((actual, expected))
    code = hashlib.sha256()
    root = Path(ar.__file__).parent
    for path in sorted(root.rglob("*.py")):
        code.update(path.relative_to(root).as_posix().encode())
        code.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return dict(
        case=case,
        rows=rows,
        method=method,
        ms=statistics.median(samples),
        samples_ms=samples,
        peak_mib=peak,
        version=ar.__version__,
        arnio_source_sha256=code.hexdigest(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, nargs="+", default=[100_000])
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    parser.add_argument("--output", type=Path, default=Path("phase2-results.json"))
    parser.add_argument(
        "--taxi-dir", type=Path, help="January 2024 NYC TLC files for forecast and join"
    )
    parser.add_argument(
        "--reference",
        type=Path,
        help="Trusted directory containing the old arnio package",
    )
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.repeat < 1 or min(args.rows) < 2:
        parser.error("Use at least two rows and one repeat")
    if args.worker:
        row = trial(
            args.cases[0], args.rows[0], args.worker, args.repeat, args.reference
        )
        print(json.dumps(row))
        return
    from importlib.metadata import PackageNotFoundError, version

    versions = {}
    for name in ("pandas", "numpy", "pyarrow", "arnio"):
        try:
            versions[name] = version(name)
        except PackageNotFoundError:
            versions[name] = None
    results = []
    report = dict(
        python=platform.python_version(),
        platform=platform.platform(),
        versions=versions,
        results=results,
    )
    env = dict(
        os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"
    )
    env.pop("ARNIO_BENCH_TAXI_DIR", None)
    if args.taxi_dir:
        if set(args.cases) - {"forecast", "join"}:
            parser.error("Use --cases forecast join for the taxi data")
        env["ARNIO_BENCH_TAXI_DIR"] = str(args.taxi_dir.resolve())
        report["input_hashes"] = {
            name: hashlib.sha256((args.taxi_dir / name).read_bytes()).hexdigest()
            for name in ("yellow_tripdata_2024-01.parquet", "taxi_zone_lookup.csv")
        }
    for n in args.rows:
        for case in args.cases:
            if case.startswith("arrow") and not versions["pyarrow"]:
                print("Skipping Arrow case without pyarrow", flush=True)
                continue
            methods = ["pandas", "arnio"]
            if case.startswith(("text-", "object-", "arrow-")) or case in (
                "clean-dedup",
                "numeric",
                "join",
            ):
                methods.append("alternative")
            if args.reference:
                methods.append("released")
            shift = len(results) // 2 % len(methods)
            for name in methods[shift:] + methods[:shift]:
                cmd = [
                    sys.executable,
                    "-I",
                    str(Path(__file__).resolve()),
                    "--worker",
                    name,
                    "--cases",
                    case,
                    "--rows",
                    str(n),
                    "--repeat",
                    str(args.repeat),
                ]
                if args.reference:
                    cmd.extend(["--reference", str(args.reference.resolve())])
                record = json.loads(subprocess.check_output(cmd, env=env))
                results.append(record)
                args.output.write_text(
                    json.dumps(report, indent=2) + "\n", encoding="utf8"
                )
                print(
                    f"{n:>8} {case:>18} {name:>12} {record['ms']:9.3f} ms "
                    f"{record['peak_mib']:7.1f} MiB",
                    flush=True,
                )


if __name__ == "__main__":
    main()
