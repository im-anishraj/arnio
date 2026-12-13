# Preview a pandas cleaning pipeline

Run [the complete example](../examples/cleaning_preview.py) with the development checkout. A preview works on an isolated copy. It does not change how direct calls to `clean` or pandas work.

Pass the same list of steps as `ar.clean` or an `ar.Pipeline`. All built-in steps are supported. Registered custom functions are rejected before running any steps because they can have external side effects. Use flat, unique string column names and scalar data.

## Interpret the result

- `READY` allows `plan.apply(df)`. It means no monitored loss was detected. Check business rules with a schema.
- `REVIEW` requires `plan.apply(df, confirm=True)`. Inspect removals, new duplicates and column type changes first.
- `BLOCKED` means distinct identifiers became equal. Revise the operations. Applying a blocked plan raises `ar.KeyConflict`.

Specify `key="id"` to track a nonblank text identifier, including through column renames. Without a key, identifier collisions are unchecked. Existing duplicates alone do not block the plan. Dropping the protected key or producing missing, blank or non-text identifiers stops the preview.

## Inspect affected records

```python
for step in plan.steps:
    print(step.operation, step.cell_edits)
    changed = df.iloc[list(step.changed_positions)]
    removed = df.iloc[list(step.removed_positions)]
    duplicates = df.iloc[list(step.new_duplicates)]
```

Each position refers to the original frame, even after an index reset. A cell changed by two operations contributes two edits. Null-to-null replacements are equal. Duplicate rows count later occurrences newly classified as duplicates at that step under pandas keep-first semantics. Row removals and duplicate creation can overlap. They must not be added to estimate rows lost.

## Memory and privacy

The preview retains snapshots of the complete input and output, plus row positions. Allow memory for intermediate copies. A sample can help estimate cost, but it cannot rule out collisions elsewhere in the full data. Prefer `preview_keys` for identifier-only changes. Use `report()` for aggregate counts. Keep the plan, original rows and any snapshots out of logs. Applying a preview to modified data raises an error. Create a new preview after any input change.
