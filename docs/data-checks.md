# Check data before a join or import

Install Arnio 2.3 or newer with `python -m pip install --upgrade "arnio>=2.3"`. Use `python -m pip install "arnio[yaml]>=2.3"` for YAML schemas. Run [the orders example](../examples/protect_orders.py) from a checkout for a complete walkthrough.

## Review customer matches

```python
import pandas as pd
import arnio as ar

orders = pd.DataFrame({"order": [101, 102, 103], "id": ["AC7", "b2", "c3"],
                       "amount": [8000, 5000, 2000]})
customers = pd.DataFrame({"id": ["AC7", "ac7", "b2", "c3"],
                          "name": ["Asha", "Ravi", "Ira", "Dev"]})
plan = ar.preview_merge(orders, customers, on="id", steps=["lower"],
                        how="left", validate="m:1", max_rows=100, protect=["amount"])
print(plan.report())
change, = plan.reassignments
assert change.left_position == 0
assert change.before == (0,) and change.after == (1,)
```

Each edit runs on the **left** key only. Asha and Ravi are different customers even though their IDs differ only in case. Step 1 would move order 101 from Asha to Ravi. Their order total still adds up to ₹15,000.

The preview accepts one shared text or whole-number key. Use compatible text columns or identical numeric dtypes. For large IDs prefer strings or nullable integers from the start. A rounded value cannot be recovered from an existing float column. Names must be unique strings and cells must be scalar. Supported edits are `strip`, `lower`, `casefold` and `unpad_digits`. Keep missing keys distinct from blank text when importing. No steps edit the right table.

The forecast counts matches for each key and supports left, inner, right and outer equality joins. It retains snapshots of both inputs and match indexes in memory. The full joined table is created only on application. Set `max_rows` to enforce an output limit. The forecast does not estimate memory in bytes.

| Decision | What to do |
|---|---|
| READY | Use `plan.apply(orders, customers)`. |
| REVIEW | Inspect gained matches, unmatched rows, extra matches or edited keys. Use `confirm=True` only after review. An unused lookup record also triggers review. |
| BLOCKED | Read `plan.blocked_reasons` and revise the data or plan. Confirmation cannot override a block. |

A lost or reassigned match, an edit that combines distinct IDs, matches on missing keys or a many-to-many expansion blocks application. Other blockers include unsafe dtypes, a change to a protected total, exceeding the row limit and violating a requested relationship. Use pandas relationship names or `1:1`, `1:m`, `m:1`, `m:m`. Even `m:m` retains the independent block on many-to-many expansions.

```python
safe = ar.preview_merge(orders, customers, on="id", validate="m:1", protect=["amount"])
assert safe.unmatched_right == (1,)  # Ravi has no order in this sample.
assert not safe.unmatched_left and not safe.blocked
joined = safe.apply(orders, customers, confirm=True)
assert joined.name.tolist() == ["Asha", "Ira", "Dev"]
```

`changes` reports gained, lost and reassigned matches at each step. Each event has one zero-based left position and tuples of right positions before and after that edit. Use `.iloc` on the original tables. If either input changes, preview again.

Protect numeric columns unique to the left input. The forecast weights each amount by the number of times its row will appear. Totals skip missing values, use decimal arithmetic and reject non-finite amounts. A reassigned amount counts each affected left row once. Totals alone can hide equal and opposite changes. Review unmatched rows and expansion counts too. The text report includes protected amounts. Use `plan.summary()` or `plan.to_json()` for aggregate counts without column names, amounts or keys.

## Protect a cleaning pipeline

```python
rules = ar.protect(ar.preserve_sum("amount"), ar.preserve_unique("order"),
                   ar.no_new_nulls("id"), ar.max_row_loss(0.01))
review = ar.preview(orders, ["strip_whitespace", "drop_duplicates"], protect=rules)
print(review.report())
assert not review.violations
```

You may also pass a list of rules. Each rule follows column renames and records its first breach. Step 0 represents the input. Removing a protected column blocks application. Uniqueness uses pandas semantics even for repeated missing values. A single missing value can still be unique. The missing-value rule checks transitions, including a newly missing cell offset by a filled one. Row loss is cumulative relative to the input and the threshold is inclusive. A later repair cannot clear an earlier violation. Direct calls to `clean` and pandas remain independent of previews.

## Compare snapshots and inspect data

```python
today = orders.assign(amount=[8000, 5500, 2000])
delta = ar.diff(orders, today, key="order")
assert delta.modified_positions == ((1, 1),)
print(delta.report())
review = ar.inspect(today, key="order")
print(review.report())
print(review.preview(today).report())
```

Both functions also work as `df.arnio.diff(after, key="order")` and `df.arnio.inspect(key="order")`. The accessor also exposes `preview` and `preview_merge`.

- Diff requires unique, nonblank and nonmissing keys in each snapshot. A modified ID appears as a removal and an addition. Index labels and row and column order do not determine identity.
- Added positions refer to the new table and removed positions to the old one. Modified positions and each column's positions are pairs of old and new row numbers. Cell counts cover matched records in shared columns. Schema changes are reported separately.
- Numeric totals and distinct counts span each complete table. JSON represents totals as decimal strings. Distribution shift is half the sum of absolute differences in observed value proportions, with missing values counted together. Zero means the proportions match and one means no overlap. It is omitted for the key and undefined for empty inputs. Exact-value comparisons can show large shifts for continuous data even when changes are small.
- Inspection ranks errors before warnings and informational findings. Duplicate rows and invalid or conflicting keys are errors. The optional key also checks for collisions from trimming. The underlying profile score is independent of these checks. The suggested preview considers eligible whitespace edits and duplicate removal. It never applies edits or chooses missing-value replacements.
- Both reports support `report()`, `summary()`, `to_json()` and `to_html()`. HTML works offline. Exports omit raw row values but can reveal column names and statistics. Treat them as private. Suggested expressions assume a frame named `df`. Review them locally.

## Enforce import rules with Arnio Guard

With version 2.6 or newer, [learn a contract](guard.md) from an approved import. Guard can allow new records while rejecting changes to protected fields on existing records. Use `diff` for a full comparison and `guard` to fail only on the selected rules.

## Check files and automate validation

```bash
arnio check orders.csv --key order
arnio check orders.csv --schema orders.json --json
arnio inspect orders.csv --html inspection.html
arnio diff previous.csv orders.csv --key order --fail-on-change
```

Use local UTF-8 CSV with a unique header. Empty fields are missing. Other fields stay text, including leading zeros and literal NA. CSV diff compares the written values and cannot infer numeric totals. Use typed DataFrames for numeric summaries. Inspection and diff accept `--json`, `--html` for stdout or `--html PATH` for a new file. Existing paths are never overwritten.

Without a schema, check fails on empty datasets and duplicate rows. With `--schema`, the schema replaces the duplicate-row rule. Create it using `ar.schema_to_json` or `ar.schema_to_yaml`. Numeric and boolean fields are interpreted according to the schema. Boolean tokens are true, false, 1 and 0. The optional unique key is checked on the original text. Status 0 indicates success, 1 a failed check or requested change detection, and 2 malformed input or usage. Inspection is informational.

Use the [GitHub Action](https://github.com/im-anishraj/arnio/blob/v2.3.0/action.yml) after checkout and Python setup.

```yaml
- name: Check orders
  uses: im-anishraj/arnio@v2.3.0
  with:
    data: fixtures/orders.csv
    key: order
    schema: fixtures/orders.json
```

Replace the example paths with your local files. The action installs its own source revision with YAML support and runs the CLI. No hosted service is required.

---

[Arnio — Trust every DataFrame.](https://arniolib.vercel.app/) · [Documentation](https://arniolib.vercel.app/docs.html)
