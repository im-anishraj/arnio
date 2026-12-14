# Preview a pandas cleaning pipeline

Use Arnio 2.2 or newer. Arnio 2.1 provides `ar.preview_keys` for single identifier columns.

Run [the complete example](../examples/cleaning_preview.py) from the repository root after installing this version. A preview works on an isolated copy. It does not change how direct calls to `clean` or pandas work.

Pass the same list of steps as `ar.clean` or an `ar.Pipeline`. All built-in steps are supported. Registered custom functions are rejected before running any steps because they can have external side effects. Use flat, unique string column names and scalar data.

## Interpret the result

- `READY` allows `plan.apply(df)`. It means no monitored loss was detected. Check business rules with a schema.
- `REVIEW` requires `plan.apply(df, confirm=True)`. Inspect removals, index resets, newly missing values, new duplicates and column type changes first. Filtering can reset the index even when all rows survive.
- `BLOCKED` means distinct identifiers became equal. Revise the operations. Applying a blocked plan raises `ar.KeyConflict`.

Specify `key="id"` to track a nonblank text identifier, including through column renames. Without a key, identifier collisions are unchecked. Existing duplicates alone do not block the plan. Dropping the protected key or producing missing, blank or non-text identifiers stops the preview.

## Inspect affected records

The following example keeps original row positions separate from index labels.

```python
import arnio as ar
import pandas as pd

df = pd.DataFrame({"id": [" AC7", "ac7", "B2", "B2"]}, index=[1, 1, 2, 2])
steps = ["strip_whitespace", "normalize_case", "drop_duplicates"]
plan = ar.preview(df, steps, key="id")
print(plan.summary())  # JSON-compatible counts, with no source values

for step in plan.steps:
    print(step.operation, step.cell_edits)
    changed = df.iloc[list(step.changed_positions)]
    removed = df.iloc[list(step.removed_positions)]
    duplicates = df.iloc[list(step.new_duplicates)]
    missing = df.iloc[list(step.new_missing_positions)]
```

Each position refers to the original frame, even after an index reset. A cell changed by two operations contributes two edits. Null-to-null replacements are equal. Duplicate rows count later occurrences newly classified as duplicates at that step under pandas keep-first semantics. Row removals and duplicate creation can overlap. They must not be added to estimate rows lost.

A null that stays null contributes zero edits. The summary counts each original row with newly missing data once across all steps. When there is no protected key, `collision_events` is `None`. A count of zero means a specified key was actually checked.

## Which penguin observations can we keep?

For an analysis of body mass, compare two decisions using [the executable example](../examples/preview_penguins.py).

```sh
python examples/preview_penguins.py
```

The script reads the [pinned Palmer Penguins CSV](https://github.com/allisonhorst/palmerpenguins/blob/8957207b78d6ccd1b4654a9dd9c9041b657478ab/inst/extdata/penguins.csv) and checks its SHA-256 digest. To run offline, supply that exact file as the first argument. The script sends no local records to a server.

| Rule | Removed | Retained |
| --- | ---: | ---: |
| Drop every row with a missing field | 11 | 333 |
| Drop only rows without a body mass | 2 | 342 |

The second rule preserves nine measurements that the first would discard. It is appropriate for this question because those nine rows have a recorded mass. Other analyses may need other fields. Confirmed output is compared with a separate pandas transformation.

Data credit goes to Kristen Gorman and Palmer Station LTER, distributed by Horst, Hill and Gorman in [palmerpenguins](https://allisonhorst.github.io/palmerpenguins/reference/penguins.html). See that page for original dataset citations.

## Memory and privacy

The preview retains snapshots of the complete input and output, plus row positions. Allow memory for intermediate copies. A sample can help estimate cost, but it cannot rule out collisions elsewhere in the full data. Prefer `preview_keys` for identifier-only changes. Use `report()` for aggregate counts. Keep the plan, original rows and any snapshots out of logs. Applying a preview to modified data raises an error. Create a new preview after any input change.

---

[Arnio — Trust every DataFrame.](https://arniolib.vercel.app/) · [Documentation](https://arniolib.vercel.app/docs.html)
