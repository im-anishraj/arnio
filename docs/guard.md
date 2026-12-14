# Arnio Guard

A join can move an order to the wrong customer while the row count and revenue stay exactly the same. Guard checks the relationship between order and customer, alongside the shape and distribution of the data.

Install Guard with `python -m pip install --upgrade "arnio>=2.6,<3"` in your project environment. From a checkout, you can also install with `python -m pip install .` and run `python examples/guard_orders.py`. The example accepts a new order and then blocks a changed customer. All inputs are local and stay unchanged.

## Learn once, check each delivery

Use a representative, approved snapshot to learn the contract. Keep the contract fixed until you deliberately review and replace it. Learning from each incoming file would normalize the very changes you want to catch.

```python
import pandas as pd
import arnio as ar

approved = pd.DataFrame({
    "order_id": [101, 102, 103],
    "customer_id": ["AC7", "b2", "c3"],
    "amount": [8000, 5000, 2000],
})
contract = ar.learn(
    approved,
    key="order_id",
    immutable=["customer_id"],
    impact="amount",
    drift=ar.DriftConfig(max_null_increase=0.02),
)
today = approved.assign(customer_id=["ac7", "b2", "c3"])
report = ar.guard(today, contract, baseline=approved)
report.show()
assert (report.status, report.changed, report.impact_total) == ("BLOCKED", 1, 8000)
```

`approved.arnio.learn(...)` and `today.arnio.guard(...)` provide the same checks. `contract.save("orders.arnio.json")` creates a new file. Use `ar.load_contract(path)` or pass the path directly to `ar.guard`. JSON works with the base installation. For `.yaml` or `.yml`, install `arnio[yaml]`.

Two inputs serve different purposes.

- **The contract** records the original column names, logical types, row count, missing counts, measurement summaries and policy. Guard always measures drift against these reference statistics. Use `ar.guard(today, ar.learn(approved))` for an aggregate check with no key matching.
- **The baseline** supplies the previous approved records when comparing keys. Retain this file separately and advance it only after approving a delivery. This lets you protect newly added orders on the next run while keeping the original drift reference. A baseline requires a key. Immutable fields require a baseline.

Guard does not keep source rows or a key-to-customer mapping in the contract. Column names, numeric endpoints, means, counts and SHA-256 digests of common labels can still disclose information. Protect contracts and reports as you would other summaries of the data. A digest of a predictable label can be guessed.

## Run from the command line

Learn from a UTF-8 CSV with a unique header. Review the contract before using it in a job.

```bash
arnio learn approved.csv --key order_id --immutable customer_id --impact amount --max-null-increase 0.02 -o orders.arnio.json
arnio guard today.csv --contract orders.arnio.json --baseline approved.csv --json
```

`learn` defaults to `approved.arnio.json` for `approved.csv`. Use `--json` to print the contract instead. Repeat `--immutable` to protect additional fields. `guard` prints text by default. `--json` prints a machine-readable report and `--html report.html` creates a new standalone report. `--html` alone prints HTML. The commands run offline and refuse to overwrite an existing output file.

| Outcome              | Exit | What to do                                                           |
| -------------------- | ---: | -------------------------------------------------------------------- |
| `PASS`               |    0 | All configured checks passed.                                        |
| `REVIEW`             |    0 | Review warnings. Use `--fail-on-warning` to exit 1 for this outcome. |
| `BLOCKED`            |    1 | Investigate a failed rule before accepting the file.                 |
| Input or usage error |    2 | Fix the arguments, contract, CSV or required baseline.               |

In Python, `report.passed` includes `REVIEW`. For a stricter gate, require `report.status == "PASS"`. Inspect `report.findings` for the rule, severity, column, message and any available count, observed value and limit. `summary()`, `to_json()` and `to_html()` provide aggregate results. An unavailable comparison produces `None` or JSON `null`. The JSON impact is a decimal string.

CSV input preserves text such as `007`, `7` and `NA`. Empty cells count as missing. Guard recognizes numeric text for measurements and preserves original strings for exact comparisons. Use consistent readers and dtypes for learning and enforcement. A typed Python integer key and a CSV text key have different types.

## Choose rules

- All learned columns are required. Extra columns are allowed unless you use `allow_extra=False` or `--strict`. Column order and the pandas index are ignored. Empty deliveries, changed logical types, unsupported mixed values and invalid keys block the import. A column learned entirely from missing values gets a review warning when first populated.
- A key must be unique, complete, nonblank and either text or integer. Matching is exact and case-sensitive. With a baseline, new keys are counted and accepted. Missing keys block the import unless `allow_removals=True` or `--allow-removals` was set when learning. Without a baseline Guard can check key validity but cannot detect removals.
- Immutable fields must agree on every matched key. Multiple changes to one order count once toward `changed`. A change from a value to missing also counts. `impact` requires a complete numeric amount column and at least one immutable field. It sums the **original** amounts on changed matched records once per key. Added and removed records are excluded. Treat the total as an indication of exposure. Actual losses would require separate evidence.
- Use `ar.validate` alongside Guard for domain rules such as acceptable ranges or email formats. Review [the data checks guide](data-checks.md) for related APIs.

## Tune drift

Limits are nonnegative fractions. A value exactly on a limit passes. Drift defaults to warnings. Set `severity="error"` or `--drift-severity error` to block on drift. Disable an individual metric with Python `None`, JSON `null` or CLI `off`.

| DriftConfig field        | CLI flag                   | Default | Measurement                                                                                                                                      |
| ------------------------ | -------------------------- | ------: | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `max_row_change`         | `--max-row-change`         |    0.50 | Absolute difference in rows divided by reference rows.                                                                                           |
| `max_null_increase`      | `--max-null-increase`      |    0.05 | Increase in the missing fraction of a column. Going from 2% to 7% is exactly 0.05.                                                               |
| `max_mean_change`        | `--max-mean-change`        |    0.20 | Absolute change in mean divided by the magnitude of the reference mean. A move from zero to nonzero exceeds any finite limit.                    |
| `max_distribution_shift` | `--max-distribution-shift` |    0.20 | Total variation distance, half the sum of absolute differences between bucket proportions. Zero means identical shares and one means no overlap. |

Means and distributions exclude missing values. Numeric buckets use the minimum, observed quarter points and maximum, with separate tails. For example, the same mean can hide a shift from constant prices to a mixture of cheaper and costlier items. Text and boolean columns with at most 64 reference labels get one bucket per label and a shared bucket for new labels. Higher-cardinality text, keys and names such as `customer_id` and `postal_code` skip distribution and mean checks. These summaries cannot detect every change within a bucket.

The CLI accepts the same drift flags on both commands. Options on `learn` are saved. Options on `guard` apply to that run only. In Python, pass a complete `DriftConfig` or copy the stored limits and change selected fields.

```python
from dataclasses import replace

limits = replace(contract.drift, max_row_change=None, severity="error")
review = ar.guard(today, contract, baseline=approved, drift=limits)
```

## Reproduce the benchmark

Run these commands from the repository with Arnio installed in the selected environment.

```bash
python -I tools/benchmark_guard.py --rows 100000 1000000 --repeat 7 --output guard.json
python -I tools/benchmark_guard.py --rows 100000 --repeat 3 --csv --output cli.json
```

Local Windows 11 medians in milliseconds using Python 3.13.15, pandas 3.1.2 and NumPy 2.5.5. The synthetic orders have integer order and customer IDs, integer amounts and a categorical status. Each case has one warm-up. Every trial checks its result, including the affected total where applicable.

| In-memory operation                   | 100,000 rows | 1,000,000 rows |
| ------------------------------------- | -----------: | -------------: |
| Learn the contract                    |        10.99 |          89.31 |
| Check schema, key and aggregates      |        10.20 |         117.93 |
| Detect doubled amounts                |        10.57 |         115.86 |
| Match shuffled orders to the baseline |        15.12 |         177.73 |
| Block reassignments on 0.1% of orders |        15.33 |         179.27 |

The 100,000-row CLI reassignment check took 1.56 seconds including process startup, reading two CSVs, loading the contract and parsing the JSON result. The in-memory timings start with DataFrames already loaded. Different hardware, types, shapes and distributions can change both results and runtime.
