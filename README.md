<div align="center">
  <picture>
    <source media="(prefers-reduced-motion: no-preference)" srcset="./assets/arnio.gif">
    <img src="https://raw.githubusercontent.com/im-anishraj/arnio/b9f71915bf230c3612e70258c48e3924b048b2a0/assets/arnio_banner.png" alt="Arnio flags a pandas join that would move an ₹8,000 order from Asha to Ravi without changing the total." width="100%">
  </picture>
</div>

# Arnio — Trust every DataFrame.

A pandas merge can pass `validate="m:1"`, keep every row and still assign an order to the wrong customer. **Arnio shows which matches would change and how much money would move** before you apply the join.

**[Play the pandas merge challenge →](https://arnio.site/challenge.html)** · [Try the playground](https://arnio.site/#merge-playground) · [Quick start](#quick-start) · [Documentation](https://arnio.site/docs.html)

[![PyPI version](https://img.shields.io/pypi/v/arnio?color=087f73)](https://pypi.org/project/arnio/)
[![Total PyPI downloads](https://img.shields.io/pepy/dt/arnio?label=PyPI%20downloads&color=6851e0)](https://pepy.tech/projects/arnio)
[![Monthly PyPI downloads](https://static.pepy.tech/badge/arnio/month)](https://pepy.tech/projects/arnio)
[![Python versions](https://img.shields.io/pypi/pyversions/arnio)](https://pypi.org/project/arnio/)
[![CI](https://img.shields.io/github/actions/workflow/status/im-anishraj/arnio/ci.yml?branch=main&label=tests)](https://github.com/im-anishraj/arnio/actions/workflows/ci.yml)
[![Apache License 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](https://github.com/im-anishraj/arnio/blob/main/LICENSE)

Also check CSVs for duplicate IDs with [Data Doctor](#data-doctor), validate schemas and detect drift with [Arnio Guard](#arnio-guard), or run checks from the [command line](#command-line).

## Three orders. Same total. Wrong customer.

Asha's customer ID is `AC7`. Ravi's is `ac7`. A routine lowercase step before a join moves an ₹8,000 order from Asha to Ravi. The join still passes a many-to-one check.

| What you check | Original IDs | Lowercased order IDs |
| --- | ---: | ---: |
| Orders matched | 3 of 3 | 3 of 3 |
| Sales total | ₹15,000 | ₹15,000 |
| Customer on order 101 | Asha | **Ravi** |
| Amount reassigned | ₹0 | **₹8,000** |

Arnio finds the exact step and the affected rows. You can review the matches locally, change the plan and try again without editing either input. The examples use synthetic data.

**Try it without installing anything.** [Track three parcels in your browser](https://arnio.site/challenge.html), [see the pandas and Arnio results side by side](https://gist.github.com/im-anishraj/5ba2c8ef21d1b54e0030eabe9553326c), or [share a synthetic case](https://github.com/im-anishraj/arnio/discussions/3327).

## Quick start

Use Python 3.10 or newer. Try the three-order example in your terminal with the built-in offline demo.

```bash
python -m pip install --upgrade "arnio>=2.6,<3"
python -m arnio demo
```

If you have several Python installations, check the active one with `python -m arnio --version`. The demo runs Data Doctor, compares two actual joins and asks whether you trust the result. Use `arnio demo --no-input` to skip the question or `arnio demo --json` for the computed results. It needs no files or network connection.

```python
import pandas as pd
import arnio as ar

orders = pd.DataFrame({
    "order": [101, 102, 103],
    "id": ["AC7", "b2", "c3"],
    "amount": [8000, 5000, 2000],
})
customers = pd.DataFrame({
    "id": ["AC7", "ac7", "b2", "c3"],
    "name": ["Asha", "Ravi", "Ira", "Dev"],
})

plan = ar.preview_merge(
    orders, customers, on="id", how="left",
    steps=["lower"], validate="m:1", protect=["amount"],
)
print(plan.report())
assert plan.blocked and plan.totals["amount"].reassigned == 8000
```

The report includes these lines.

```text
Changed matches: 1   Reassignments: 1
First change: step 1 (lower), left position 0
'amount': 15000 -> 15000   Reassigned: 8000
A left row would switch to a different right match.
Recommendation: BLOCKED
```

**Keep the original spelling.** The revised preview shows one unused customer record. After checking that it belongs to Ravi, you can confirm the join.

```python
safe = ar.preview_merge(orders, customers, on="id", validate="m:1", protect=["amount"])
assert safe.unmatched_right == (1,) and not safe.unmatched_left

joined = safe.apply(orders, customers, confirm=True)
assert joined["name"].tolist() == ["Asha", "Ira", "Dev"]
```

[Run the complete example](https://github.com/im-anishraj/arnio/blob/v2.4.0/examples/protect_orders.py) · [Explore all 16 combinations in the browser](https://arnio.site/#merge-playground)

## Data Doctor

Start with an unfamiliar CSV. The HTML report works offline. Toggle errors, warnings and suggestions, then expand a finding to see Python code for reviewing the affected data.

```bash
arnio doctor orders.csv --key order
arnio doctor orders.csv --key order --html diagnosis.html
arnio doctor orders.csv --key order --json --fail-on-error
```

You can also use `ar.doctor(df)` or `df.arnio.doctor()` in Python.

```python
import pandas as pd
import arnio as ar

sales = pd.DataFrame({
    "order": [101, 102, 103, 104, 105],
    "status": [" paid ", "paid", "paid", "pending", "paid"],
    "email": ["a@example.org", "bad", None, "b@example.org", "c@example.org"],
    "amount": [11, 12, 13, 14, 900],
})
diagnosis = ar.doctor(sales, key="order")
diagnosis.show()
assert diagnosis.summary()["invalid_emails"] == 1
assert diagnosis.summary()["outliers"] == 1

review = diagnosis.preview(sales)
print(review.report())
assert sales.loc[0, "status"] == " paid "
```

The preview combines proposed whitespace trimming and duplicate removal. It leaves unusual amounts, email addresses and missing values for you to review. Check `review.blocked` and `review.requires_review` before applying a plan. Use `diagnosis.to_json()` or `diagnosis.to_html()` to share aggregate results. These include column names and counts and omit source rows.

- **Errors** cover empty datasets, duplicate rows and key problems. The report command exits with 0 when it finishes. Add `--fail-on-error` to return 1 for errors. Invalid input returns 2.
- **Warnings** include mixed types, blank or missing values and format problems in email-named columns. Data Doctor flags values outside the 1.5 IQR fences for columns with at least five finite measurements. These are review prompts. CSV values stay as text, with temporary parsing for numeric checks. A column with at least 80% numeric text and some failed parses gets a mixed-text warning. The key, common identifier names and zero-padded codes skip numeric checks.
- **Memory estimates** compare pandas deep memory usage before and after trial conversions of repeated strings to categories and integers to smaller types. Savings include only candidates that round-trip to the original values and use fewer bytes. The percentage uses total DataFrame memory including the index. Review future values and category semantics before changing a dtype.

## Arnio Guard

**New in 2.6.0.** Keep accepting new orders while catching a change to the customer on an existing order. Learn a contract from a trusted snapshot, review its limits and run it on each import.

```python
import pandas as pd
import arnio as ar

approved = pd.DataFrame({
    "order_id": [101, 102, 103],
    "customer_id": ["AC7", "b2", "c3"],
    "amount": [8000, 5000, 2000],
})
contract = ar.learn(approved, key="order_id", immutable=["customer_id"],
                    impact="amount", drift=ar.DriftConfig(max_null_increase=0.02))
incoming_orders = approved.assign(customer_id=["ac7", "b2", "c3"])
result = ar.guard(incoming_orders, contract, baseline=approved)
result.show()
assert result.blocked and result.changed == 1 and result.impact_total == 8000
```

The affected amount is the sum of the original amounts on changed orders. Each affected order counts once. For immutable fields, supply a trusted baseline each time. The contract stores aggregate statistics and rules. It contains no customer mapping.

```bash
arnio learn approved.csv --key order_id --immutable customer_id --impact amount -o orders.arnio.json
arnio guard today.csv --contract orders.arnio.json --baseline approved.csv --json
```

A warning returns **REVIEW**. Add `--fail-on-warning` to fail the job on warnings too. A broken rule returns **BLOCKED** and exit code 1. [Read the Guard guide](https://github.com/im-anishraj/arnio/blob/main/docs/guard.md) or [run the self-contained example](https://github.com/im-anishraj/arnio/blob/main/examples/guard_orders.py).

## Choose a check

| Question | Start with |
| --- | --- |
| Can I accept this import under my approved rules? | `ar.guard(today, contract, baseline=approved)` |
| What needs attention in a new dataset? | `ar.doctor(df).show()` |
| Could a join duplicate revenue or switch a customer? | `ar.preview_merge(left, right, on="id", protect=["amount"])` |
| Which step makes two IDs identical? | `ar.preview_keys(df, key="id", steps=["strip", "lower"])` |
| Will cleaning remove rows or change a total? | `ar.preview(df, steps, protect=[ar.preserve_sum("amount")])` |
| Which records changed since yesterday? | `ar.diff(yesterday, today, key="order")` |
| What should I investigate first? | `ar.inspect(df, key="order")` |
| Does this import satisfy my schema? | `ar.validate(df, schema)` or `ar.check(df, schema)` |
| How complete and consistent is the data? | `ar.profile(df)` and `ar.suggest(df)` |

Pandas users can also call `df.arnio.inspect()`, `df.arnio.preview(steps)`, `df.arnio.diff(other, key="id")` and `df.arnio.preview_merge(other, on="id")`.

## Benchmarks

**On 2,964,624 [NYC taxi trips](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), Arnio previewed and applied a protected join in 82.19 ms.** A pandas lookup took 90.93 ms and a validated pandas merge took 147.12 ms. All three produced the same rows and totals. Arnio used 45 MiB more peak memory than the lookup. When we duplicated the busiest pickup zone, Arnio blocked the join before it could add 145,240 rows.

### How fast is Arnio on one million rows?

The Arnio 2.4 code had a lower median time than the fastest pandas implementation tested on **12 of 12 synthetic workloads** at both sizes. The two time columns show one million rows. The speedup columns compare the median times at each size. Higher is faster for Arnio.

| Workload | Arnio (ms) | Best pandas (ms) | 1M speedup | 100K speedup |
| --- | ---: | ---: | ---: | ---: |
| Preview a join with dense IDs | 7.922 | 11.666 | 1.47× | 1.77× |
| Preview a join with sparse IDs | 44.292 | 118.267 | **2.67×** | 2.06× |
| Detect a 4× join expansion | 13.477 | 24.051 | 1.78× | 2.36× |
| Preview and apply a protected left join | 16.443 | 21.341 | 1.30× | 1.02× |
| Clean repeated Python strings | 56.492 | 82.713 | 1.46× | 1.25× |
| Clean unique Python strings | 182.462 | 242.974 | 1.33× | 1.37× |
| Clean repeated object strings | 41.874 | 46.582 | 1.11× | 1.13× |
| Clean repeated Arrow strings | 23.769 | 52.833 | **2.22×** | 2.03× |
| Clean unique Arrow strings | 23.096 | 69.085 | **2.99×** | 2.36× |
| Clean and deduplicate | 124.464 | 187.707 | 1.51× | 1.36× |
| Deduplicate integer rows | 45.183 | 78.757 | 1.74× | 1.51× |
| Validate numeric ranges | 1.986 | 2.057 | 1.04× | 1.49× |

**Two results were near ties.** Numeric validation at one million rows and the protected join at 100,000 rows changed winners between rounds. Arnio led in both rounds for the other 22 workload and size combinations.

We ran each synthetic case seven times in each of two fresh processes on one Windows 11 laptop with Python 3.13, pandas 3.1.2 and PyArrow 26.0.0. We pooled all 14 timings per method, checked outputs against pandas and excluded input loading. Text cleaning trims and lowercases store names. Results can vary with string storage, key distribution and hardware.

[Full results and peak memory](https://github.com/im-anishraj/arnio/blob/v2.4.0/docs/performance.md) · [Raw timings](https://github.com/im-anishraj/arnio/blob/v2.4.0/docs/performance-rerun.json) · [Benchmark code](https://github.com/im-anishraj/arnio/blob/v2.4.0/tools/benchmark_phase2.py)

## Give cleaning a budget

This import has one missing note. Dropping every row with a missing value would also remove a valid order worth ₹5,000.

```python
incoming = orders.assign(note=["paid", None, "paid"])
rules = ar.protect(
    ar.preserve_sum("amount"),
    ar.preserve_unique("order"),
    ar.no_new_nulls("id"),
    ar.max_row_loss(0.01),
)
review = ar.preview(incoming, ["drop_nulls"], protect=rules)
assert review.blocked and review.removed_positions == (1,)

# Filter only on fields required to fulfil an order.
revised = ar.preview(incoming, [
    ("drop_nulls", {"columns": ["order", "id", "amount"]}),
], protect=rules)
assert not revised.removed_positions
cleaned = revised.apply(incoming, confirm=True)
assert len(cleaned) == 3
```

| Decision | What happens next |
| --- | --- |
| **READY** | Apply the plan to the unchanged input. |
| **REVIEW** | Inspect changes and pass `confirm=True` when you accept them. |
| **BLOCKED** | Revise the steps or data. Confirmation cannot override a block. |

Positions are zero-based and refer to the original rows, even when index labels repeat. Steps start at 1. Step 0 means a rule failed on the input. A later step cannot erase an earlier violation.

## Compare imports and inspect a file

```python
today = orders.assign(amount=[8000, 5500, 2000])
changes = ar.diff(orders, today, key="order")
assert changes.modified_positions == ((1, 1),)
print(changes.report())

inspection = ar.inspect(incoming, key="order")
print(inspection.report())
html = inspection.to_html()
```

Diff aligns records by a unique, nonblank key. Reordering rows does not count as an edit. A changed identifier appears as one removal and one addition. Both reports support `to_json()` and offline `to_html()` exports. These omit individual row values but can reveal column names and aggregate statistics.

## Validate and reuse a pipeline

```python
schema = ar.Schema({
    "order": ar.Int(nullable=False, unique=True),
    "id": ar.String(nullable=False, min_length=1),
    "amount": ar.Float(min=0, nullable=False),
}, strict=True)

result = ar.validate(orders, schema)
assert result.passed
ar.check(orders, schema)  # Raises ValidationError on failure.

pipeline = ar.Pipeline([("strip_whitespace", {"columns": ["id"]})])
restored = ar.Pipeline.from_json(pipeline.to_json())
assert restored.run(orders).equals(orders)
```

Use `ar.infer_schema(df)` for a starting point. Review it before enforcing it. Save schemas with `ar.schema_to_json(schema)`. Install `arnio[yaml]` for YAML support.

## Command line

```bash
arnio check orders.csv --key order
arnio check orders.csv --schema orders.json --json
arnio inspect orders.csv --html inspection.html
arnio diff yesterday.csv today.csv --key order --fail-on-change
arnio learn orders.csv --key order
arnio guard today.csv --contract orders.arnio.json --fail-on-warning
arnio steps
arnio info
```

The CLI reads local UTF-8 CSV files as text. Leading zeros and literal `NA` survive. Empty fields are missing. Use typed DataFrames for numeric summaries. Without a schema, `check` rejects empty datasets and duplicate rows. A schema replaces the duplicate-row check. Use `--key` to check for missing or repeated identifiers.

Exit codes are **0** for success, **1** for a failed check or requested change detection, and **2** for invalid input or usage. HTML output requires a new file path. Use `python -m arnio` if the launcher is outside your shell's search path.

### Update notices

The `learn` and `guard` commands always run offline. After other eligible text commands succeed in an interactive terminal, Arnio checks PyPI at most once every 24 hours. When a newer stable release supports your Python environment, a notice on stderr shows both versions and the upgrade command. You decide when to run it.

To check immediately, run `arnio update-check` or use `print(ar.check_for_updates())` in Python. For scripts, `arnio update-check --json` returns `installed`, `latest` and `update_available`. If the check is inconclusive, the last two fields are `null` and the command exits with code 2.

Set `ARNIO_DISABLE_UPDATE_CHECK=1` to disable automatic checks. They also stay off in CI, with `PIP_NO_INDEX`, when streams are redirected, and for help, version, JSON or HTML output. Explicit checks still work. Imports and Python data operations never trigger a check.

The request fetches Arnio's public package listing from PyPI. It sends no filenames, data, installed version or usage statistics. An empty file in the user cache records the time of the last automatic attempt. Offline failures are silent during normal commands.

### Check a CSV in GitHub Actions

Add this step after checkout and Python setup. Replace the sample paths with files from your repository.

```yaml
- name: Check orders
  uses: im-anishraj/arnio@v2.4.0
  with:
    data: fixtures/orders.csv
    key: order
    schema: fixtures/orders.json
```

## Limits worth knowing

- Merge previews support one shared text or whole-number key and the four standard equality joins. Only the left key is edited. Missing-key matches and many-to-many expansions block application.
- Forecasting counts matches without building the joined table. Previews hold input snapshots in memory. Set `max_rows` to cap the proposed output. [Read the benchmark methodology](https://github.com/im-anishraj/arnio/blob/v2.4.0/docs/performance.md#how-the-comparisons-work).
- Protection applies when you use the preview and its `apply` method. Direct calls to `ar.clean`, `Pipeline.run` and pandas run independently.
- Validation, profiling and cleaning also accept lists of records and dictionaries of columns. Cleaning either form returns a list of records. Full previews and dataset comparisons require pandas DataFrames.

## Upgrading from 2.0.0

- Value-level `Issue.row_index` fields are positions. Use `df.iloc[issue.row_index]`. A capped validation result can have hidden errors. Check `passed` before relying on the visible issue count.
- Integer rules reject fractions and non-finite values. Empty column lists select nothing. Unknown column names raise errors.
- In 2.3, new JSON pipelines preserve typed replacement keys. Regenerate older pipelines if their numeric keys were converted to strings. Use the 2.3 reader for the new format.
- For V1 users, see the [migration guide](https://arnio.site/docs.html#migration) and [legacy source](https://github.com/im-anishraj/arnio/tree/legacy/native-v1).

## Contributors

<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="./assets/contributors.gif">
  <source media="(prefers-reduced-motion: reduce)" srcset="./assets/contributors.png">
  <img src="https://raw.githubusercontent.com/im-anishraj/arnio/main/assets/contributors.png" alt="GitHub avatars of 281 Arnio contributors" width="100%">
</picture>

[Find a contributor by username](https://github.com/im-anishraj/arnio/blob/main/docs/contributors.md)

## Learn more

- [Download history](https://pepy.tech/projects/arnio) · The badges count downloads from PyPI and known mirrors. For monthly counts excluding mirrors, see [PyPI Stats](https://pypistats.org/packages/arnio).
- [Merge, comparison and protection guide](https://github.com/im-anishraj/arnio/blob/v2.4.0/docs/data-checks.md)
- [How a targeted filter saves nine penguin observations](https://github.com/im-anishraj/arnio/blob/v2.4.0/docs/cleaning-preview.md#which-penguin-observations-can-we-keep)
- [Contribute](https://github.com/im-anishraj/arnio/blob/main/CONTRIBUTING.md) · [Report an issue with synthetic data](https://github.com/im-anishraj/arnio/issues)

## License

Arnio uses the [Apache License 2.0](https://github.com/im-anishraj/arnio/blob/main/LICENSE). The [original MIT notice](https://github.com/im-anishraj/arnio/blob/main/NOTICE.txt) covers earlier work included in this repository. When redistributing Arnio, include both files.

[Arnio 2.5.0](https://github.com/im-anishraj/arnio/blob/v2.5.0/LICENSE) and earlier MIT releases keep their original terms.

