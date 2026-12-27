<div align="center">
  <img src="https://raw.githubusercontent.com/im-anishraj/arnio/main/assets/Icon.png" alt="Arnio" width="96">
</div>

# Arnio — Trust every DataFrame.

**Check a pandas join before it changes your results.** Arnio finds missing matches, duplicated rows and IDs that switch records during cleaning. See which rows are affected and measure the impact before you apply a change.

| Your work | What can go wrong? | Try it |
| --- | --- | --- |
| Developers | A deployment log has 1,000 requests, but only 500 link to a known build. | [Check builds](#developers) |
| Data scientists | Model accuracy looks perfect because the join silently dropped a sample. | [Check predictions](#data-scientists) |
| Data analysts | A join on user ID alone credits 100 search clicks to a navigation test. | [Check attribution](#data-analysts) |

[Quick start](#quick-start) · [Documentation](https://arnio.site/docs.html) · [Play the pandas merge challenge](https://arnio.site/challenge.html) · [Try the playground](https://arnio.site/#merge-playground)

[![PyPI version](https://img.shields.io/pypi/v/arnio?color=087f73)](https://pypi.org/project/arnio/)
[![Total PyPI downloads](https://img.shields.io/pepy/dt/arnio?label=PyPI%20downloads&color=6851e0)](https://pepy.tech/projects/arnio)
[![Monthly PyPI downloads](https://static.pepy.tech/badge/arnio/month)](https://pepy.tech/projects/arnio)
[![Python versions](https://img.shields.io/pypi/pyversions/arnio)](https://pypi.org/project/arnio/)
[![CI](https://img.shields.io/github/actions/workflow/status/im-anishraj/arnio/ci.yml?branch=main&label=tests)](https://github.com/im-anishraj/arnio/actions/workflows/ci.yml)
[![Apache License 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](https://github.com/im-anishraj/arnio/blob/main/LICENSE)

Also check CSVs for duplicate IDs with [Data Doctor](#data-doctor), validate schemas and detect drift with [Arnio Guard](#arnio-guard), or run checks from the [command line](#command-line).

## Quick start

Use Python 3.10 or newer. These examples use **Arnio 2.6.1**. To run them from this checkout, install the package from the repository root.

```bash
python -m pip install .
python -m arnio --version
```

For the current PyPI release, run `python -m pip install --upgrade arnio`. Check the installed version before trying the 2.6.1 examples. Try the built-in offline demo with `python -m arnio demo` or use `python -m arnio demo --no-input` in a script.

The next three examples run independently with small, synthetic inputs. `validate` checks key uniqueness. `require_match` checks whether every row on the selected side has a match. A blocked preview cannot be applied, even with `confirm=True`.

### Developers

**Find deployments with no matching build.** Your deployment dashboard joins traffic to build metadata. Build numbers repeat across services, so matching on the number alone can credit the wrong service. The worker ran build 42, but its latest recorded build is 41.

```python
import pandas as pd
import arnio as ar

traffic = pd.DataFrame({
    "service": ["api", "api", "worker", "worker"],
    "build": [42, 42, 42, 42],
    "requests": [300, 200, 200, 300],
})
builds = pd.DataFrame({
    "service": ["api", "worker"],
    "build": [42, 41],
    "commit": ["a2f91e", "b801cc"],
})

plan = ar.preview_merge(
    traffic, builds, on=["service", "build"],
    validate="m:1", require_match="left", protect=["requests"],
)
print(plan.blocked, plan.unmatched_left)
print(plan.totals["requests"].unmatched)
```

```text
True (2, 3)
500
```

All 1,000 requests survive a left join. The two worker rows account for 500 requests with no commit. Restore the missing worker build in the registry and rerun the check before attributing traffic.

<details>
<summary>Rerun after recovering the build record</summary>

Continue the example with the worker record recovered from the build log. The older build stays in the registry, so review the unused row before confirming.

```python
worker = pd.DataFrame({"service": ["worker"], "build": [42], "commit": ["dc52ab"]})
registry = pd.concat([builds, worker], ignore_index=True)
fixed = ar.preview_merge(
    traffic, registry, on=["service", "build"],
    validate="m:1", require_match="left", protect=["requests"],
)
assert not fixed.blocked and fixed.unmatched_right == (1,)
# The unused build at position 1 is worker 41, outside this traffic window.
attributed = fixed.apply(traffic, registry, confirm=True)
assert attributed.groupby("commit").requests.sum()["dc52ab"] == 500
```

</details>

### Data scientists

**Catch a missing prediction before scoring.** A prediction export contains sample 5 instead of sample 4. Both tables have four unique IDs, so pandas accepts the one-to-one join. Check that every label and every prediction has a partner before reporting accuracy.

```python
import pandas as pd
import arnio as ar

labels = pd.DataFrame({"sample": [1, 2, 3, 4], "label": [0, 1, 0, 1]})
scores = pd.DataFrame({"sample": [1, 2, 3, 5], "pred": [0, 1, 0, 0]})

joined = labels.merge(scores, on="sample", validate="1:1")
print(f"Accuracy: {joined.label.eq(joined.pred).mean():.0%}")

plan = ar.preview_merge(
    labels, scores, on="sample", how="inner",
    validate="1:1", require_match="both",
)
print(f"Label coverage: {plan.coverage['left']['rate']:.0%}")
print(plan.summary()["recommendation"])
```

```text
Accuracy: 100%
Label coverage: 75%
BLOCKED
```

Only three samples contributed to the score. Check the evaluation split and regenerate the predictions. The missing prediction means the full accuracy is unknown.

### Data analysts

**Keep clicks in the right experiment.** A click report joins events to A/B test assignments by user. User 7 belongs to the navigation test, but there is no search assignment for that user. A join on user alone puts those search clicks into the navigation results.

```python
import pandas as pd
import arnio as ar

events = pd.DataFrame({
    "test": ["nav", "search", "nav", "nav"],
    "user": [7, 7, 7, 8],
    "clicks": [1, 100, 3, 2],
})
assignments = pd.DataFrame({
    "test": ["nav", "nav", "search"],
    "user": [7, 8, 9],
    "variant": ["A", "B", "B"],
})

plan = events.arnio.preview_merge(
    assignments, on=["test", "user"],
    validate="m:1", require_match="left", protect=["clicks"],
)
print(plan.unmatched_left, plan.totals["clicks"].unmatched)
```

```text
(1,) 100
```

A user-only join would credit variant A with 104 clicks. Just 4 belong to the navigation test. Inspect the 100 search clicks at row position 1 and check the assignment log before publishing the dashboard.

Use `plan.diagnostics()` for zero-based row positions and `plan.to_json(include_coverage=True)` for counts and rates without raw keys or amounts. On composite keys, `steps={"service": ["strip"]}` trims only the left service name. Omit `require_match` to leave unmatched rows for review. Check `plan.blocked` and `plan.requires_review` before calling `plan.apply(left, right)` on the original inputs.

### A match can still point to the wrong record

Lowercasing `AC7` to `ac7` moves an ₹8,000 order to another customer. Every order still matches and the total stays the same. [Try all 16 combinations](https://arnio.site/#merge-playground) or [run the complete example](https://github.com/im-anishraj/arnio/blob/v2.4.0/examples/protect_orders.py).

<details>
<summary>Watch the customer reassignment demo</summary>

![Arnio catches a changed customer match despite an unchanged total](./assets/arnio.gif)

</details>

## Data Doctor

Check a support ticket export for invalid reporter emails and unusually slow responses. The HTML report works offline.

```bash
arnio doctor tickets.csv --key ticket_id
arnio doctor tickets.csv --key ticket_id --html diagnosis.html
arnio doctor tickets.csv --key ticket_id --json --fail-on-error
```

```python
import pandas as pd
import arnio as ar

tickets = pd.DataFrame({
    "ticket_id": [101, 102, 103, 104, 105],
    "queue": [" api ", "web", "api", "web", "api"],
    "email": ["a@example.org", "bad", None, "b@example.org", "c@example.org"],
    "response_ms": [11, 12, 13, 14, 900],
})
diagnosis = tickets.arnio.doctor(key="ticket_id")
diagnosis.show()
assert diagnosis.summary()["invalid_emails"] == 1
assert diagnosis.summary()["outliers"] == 1

review = diagnosis.preview(tickets)
assert tickets.loc[0, "queue"] == " api "
profile = ar.profile(tickets, exclude_columns=["email"])
assert "email" not in profile.columns
```

The preview proposes whitespace trimming and duplicate removal. Investigate the 900 ms observation before deciding whether to exclude it. In 2.6.1, `exclude_columns` keeps the email column out of profiles and suggestions. Duplicate detection still compares complete rows. This option applies to `profile` and `suggest` only.

- **Errors** cover empty datasets, duplicate rows and key problems. The report command exits with 0 when it finishes. Add `--fail-on-error` to return 1 for errors. Invalid input returns 2.
- **Warnings** include mixed types, blank or missing values and format problems in email-named columns. Data Doctor flags values outside the 1.5 IQR fences for columns with at least five finite measurements. These are review prompts. CSV values stay as text, with temporary parsing for numeric checks. A column with at least 80% numeric text and some failed parses gets a mixed-text warning. The key, common identifier names and zero-padded codes skip numeric checks.
- **Memory estimates** compare pandas deep memory usage before and after trial conversions of repeated strings to categories and integers to smaller types. Savings include only candidates that round-trip to the original values and use fewer bytes. The percentage uses total DataFrame memory including the index. Review future values and category semantics before changing a dtype.

## Arnio Guard

An experiment assignment should stay fixed once a user starts seeing a variant. Learn a contract from an approved snapshot and check the next daily import for unexpected switches.

```python
import pandas as pd
import arnio as ar

approved = pd.DataFrame({
    "user_id": [101, 102, 103],
    "variant": ["A", "B", "A"],
    "sessions": [42, 15, 8],
})
contract = ar.learn(approved, key="user_id", immutable=["variant"],
                    impact="sessions", drift=ar.DriftConfig(max_null_increase=0.02))
today = approved.assign(variant=["B", "B", "A"])
result = ar.guard(today, contract, baseline=approved)
assert result.blocked and result.changed == 1 and result.impact_total == 42
```

User 101 switched variants. Their 42 sessions come from the original snapshot. Keep that baseline for future checks because the contract stores aggregate statistics and rules.

```bash
arnio learn approved.csv --key user_id --immutable variant --impact sessions -o experiment.arnio.json
arnio guard today.csv --contract experiment.arnio.json --baseline approved.csv --json
```

A warning returns **REVIEW**. Add `--fail-on-warning` to fail the job on warnings too. A broken rule returns **BLOCKED** and exit code 1. [Read the Guard guide](https://github.com/im-anishraj/arnio/blob/main/docs/guard.md) or [run the self-contained example](https://github.com/im-anishraj/arnio/blob/main/examples/guard_orders.py).

## Choose a check

[Explore Arnio’s architecture](https://github.com/im-anishraj/arnio/blob/main/docs/architecture.md) or [trace order 101 through a merge preview](https://arnio.site/architecture.html#order).

| Question | Start with |
| --- | --- |
| Can I accept this import under my approved rules? | `ar.guard(today, contract, baseline=approved)` |
| What needs attention in a new dataset? | `ar.doctor(df).show()` |
| Could a join double-count events? | `ar.preview_merge(left, right, on="id", protect=["clicks"])` |
| Which step makes two IDs identical? | `ar.preview_keys(df, key="id", steps=["strip", "lower"])` |
| Will cleaning remove rows or change a total? | `ar.preview(df, steps, protect=[ar.preserve_sum("seconds")])` |
| Which records changed since yesterday? | `ar.diff(yesterday, today, key="sample")` |
| What should I investigate first? | `ar.inspect(df, key="sample")` |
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

A sensor can have a valid reading even when the technician left no note. Dropping every row with a missing value would discard 30 seconds of observation time.

```python
import pandas as pd
import arnio as ar

readings = pd.DataFrame({
    "sample": [101, 102, 103],
    "station": ["east", "east", "west"],
    "seconds": [10, 30, 20],
})
incoming = readings.assign(note=["ok", None, "ok"])
rules = ar.protect(
    ar.preserve_sum("seconds"),
    ar.preserve_unique("sample"),
    ar.no_new_nulls("station"),
    ar.max_row_loss(0.01),
)
review = ar.preview(incoming, ["drop_nulls"], protect=rules)
assert review.blocked and review.removed_positions == (1,)

revised = ar.preview(incoming, [
    ("drop_nulls", {"columns": ["sample", "station", "seconds"]}),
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

Compare the sensor readings above with a corrected export. Sample 102 now covers 35 seconds.

```python
today = readings.assign(seconds=[10, 35, 20])
changes = ar.diff(readings, today, key="sample")
assert changes.modified_positions == ((1, 1),)
print(changes.report())

inspection = ar.inspect(incoming, key="sample")
html = inspection.to_html()
```

Diff aligns records by a unique, nonblank key. Reordering rows does not count as an edit. A changed identifier appears as one removal and one addition. Both reports support `to_json()` and offline `to_html()` exports. These omit individual row values but can reveal column names and aggregate statistics.

## Validate and reuse a pipeline

Enforce the sensor schema and reuse the same station cleanup on the next batch.

```python
schema = ar.Schema({
    "sample": ar.Int(nullable=False, unique=True),
    "station": ar.String(nullable=False, min_length=1),
    "seconds": ar.Int(min=1, nullable=False),
}, strict=True)

result = ar.validate(readings, schema)
assert result.passed
ar.check(readings, schema)  # Raises ValidationError on failure.

pipeline = ar.Pipeline([("strip_whitespace", {"columns": ["station"]})])
restored = ar.Pipeline.from_json(pipeline.to_json())
assert restored.run(readings).equals(readings)
```

Use `ar.infer_schema(df)` for a starting point. Review it before enforcing it. Save schemas with `ar.schema_to_json(schema)`. Install `arnio[yaml]` for YAML support.

## Command line

```bash
arnio check readings.csv --key sample
arnio check readings.csv --schema readings.json --json
arnio inspect readings.csv --html inspection.html
arnio diff yesterday.csv today.csv --key sample --fail-on-change
arnio learn readings.csv --key sample -o readings.arnio.json
arnio guard today.csv --contract readings.arnio.json --fail-on-warning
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
- name: Check readings
  uses: im-anishraj/arnio@v2.4.0
  with:
    data: fixtures/readings.csv
    key: sample
    schema: fixtures/readings.json
```

## Limits worth knowing

- Merge previews support one or more shared text or whole-number keys and the four standard equality joins. Edits affect only the left table. Missing-key matches and many-to-many expansions block application.
- Forecasting counts matches without building the joined table. Previews hold input snapshots in memory. Set `max_rows` to cap the proposed output. [Read the benchmark methodology](https://github.com/im-anishraj/arnio/blob/v2.4.0/docs/performance.md#how-the-comparisons-work).
- Protection applies when you use the preview and its `apply` method. Direct calls to `ar.clean`, `Pipeline.run` and pandas run independently.
- Validation, profiling and cleaning also accept lists of records and dictionaries of columns. Cleaning either form returns a list of records. Full previews and dataset comparisons require pandas DataFrames.

## Upgrading from 2.0.0

- Value-level `Issue.row_index` fields are positions. Use `df.iloc[issue.row_index]`. A capped validation result can have hidden errors. Check `passed` before relying on the visible issue count.
- Integer rules reject fractions and non-finite values. Empty column lists select nothing. Unknown column names raise errors.
- In 2.3, new JSON pipelines preserve typed replacement keys. Regenerate older pipelines if their numeric keys were converted to strings. Use the 2.3 reader for the new format.
- For V1 users, see the [migration guide](https://arnio.site/docs.html#migration) and [legacy source](https://github.com/im-anishraj/arnio/tree/legacy/native-v1).

## Contributors

**New here?** [Try two model data checks](https://github.com/im-anishraj/arnio/blob/main/docs/gsoc-2027.md#try-the-examples) and explore [Arnio's proposed GSoC 2027 projects](https://github.com/im-anishraj/arnio/blob/main/docs/gsoc-2027.md). Contributions are welcome year-round.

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

