<div align="center">
<img src="https://raw.githubusercontent.com/im-anishraj/arnio/9637ec31157420b195c6a16a411336acaae6d295/assets/arnio_banner.png" alt="Arnio: Data trust for Python" width="800">

Check a pandas DataFrame and preview changes to its identifiers.

[![PyPI](https://img.shields.io/pypi/v/arnio)](https://pypi.org/project/arnio/)
[![Python](https://img.shields.io/pypi/pyversions/arnio)](https://pypi.org/project/arnio/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/im-anishraj/arnio/blob/main/LICENSE)

</div>

---

[Quick start](#quick-start) · [CLI](#command-line) · [Documentation](https://arniolib.vercel.app/docs.html) · [API](https://arniolib.vercel.app/api.html) · [Contributing](https://github.com/im-anishraj/arnio/blob/main/CONTRIBUTING.md)

**Moving from V1?** V2 uses pandas DataFrames directly. The [migration guide](https://arniolib.vercel.app/docs.html#migration) covers the change. The [native V1 source and docs](https://github.com/im-anishraj/arnio/tree/legacy/native-v1) remain available.

## Catch a customer ID collision before cleaning

Two customer IDs can become identical after trimming spaces and lowercasing.
A later deduplication on that key could discard a real customer. Arnio shows
the first operation that creates each conflict and the original row positions.

Use Python 3.10 or newer in a fresh virtual environment. The key check below
requires Arnio 2.1+. Full cleaning previews and the CLI require Arnio 2.2+.

```bash
python -m pip install --upgrade arnio
python -c "import arnio; print(arnio.__version__)"
```

If your index does not yet offer 2.2, run `python -m pip install .` from the
2.2 source checkout to try the new features. The [quick start](#quick-start)
also works on 2.0.0.

```python
import pandas as pd
import arnio as ar

customers = pd.DataFrame({
    "id": [" AC7", "ac7", "B2", "B2"],
    "balance": [5000, 8000, 10, 11],
})
review = ar.preview_keys(customers, key="id", steps=["strip", "lower"])
print(review.existing_duplicates)  # ((2, 3),)
print(review.collisions)  # (Collision(step=2, operation='lower', positions=(0, 1)),)

if review.blocked:
    rows = customers.iloc[list(review.collisions[0].positions)]
    print(review.summary())  # counts only
else:
    cleaned = review.apply(customers)
```

Calling `apply` on a blocked plan raises `ar.KeyConflict`. An allowed plan
returns a copy with the same rows and index. If the key values, key dtype,
row order of distinct keys or index changed, preview again. Edits to unrelated
columns are retained. Pre-existing duplicates remain in the output. Check
uniqueness separately if your pipeline requires it.

The preview handles one nonblank text key and the operations `strip`, `lower`,
`casefold` and `unpad_digits` (ASCII digits only). Steps start at 1. Row
positions start at 0 and work even when labels repeat. Read IDs as text during
import to preserve leading zeros. Only explicitly previewed edits are checked.
Ordinary pandas operations and `ar.clean` run independently.

The plan stores the key and index in memory. Avoid serializing the whole object
to logs. Use `summary()` for aggregate counts. See [the complete example](https://github.com/im-anishraj/arnio/blob/main/examples/key_preview.py) for a blocked plan and a safe alternative.

## Preview an entire cleaning pipeline

**Requires Arnio 2.2+.** Use `ar.preview` to inspect changes before applying
a pipeline. On 2.1, use `ar.preview_keys` to check a single identifier column.

```python
import arnio as ar
import pandas as pd

orders = pd.DataFrame({"id": [" Q7", "q7", "B2"], "amount": [25, 25, 10]})
steps = ["strip_whitespace", "normalize_case", "drop_duplicates"]
plan = ar.preview(orders, steps, key="id")
print(plan.report())
print(plan.removed_positions)  # (1,)
print(plan.collisions[0].positions)  # (0, 1)

# Keep the distinct IDs. Strip spaces without changing case.
safe = ar.preview(orders, ["strip_whitespace"], key="id")
cleaned_orders = safe.apply(orders)
```

A blocked preview refuses to apply the transformation even with confirmation. When the report says `REVIEW`, inspect the original rows with `orders.iloc[list(plan.removed_positions)]` before calling `plan.apply(orders, confirm=True)`. See the [guide](https://github.com/im-anishraj/arnio/blob/main/docs/cleaning-preview.md) for counts, data handling and memory use.

Try the [Palmer Penguins walkthrough](https://github.com/im-anishraj/arnio/blob/main/docs/cleaning-preview.md#which-penguin-observations-can-we-keep) to see why a targeted null filter keeps nine additional observations. Review [the benchmark and its limitations](https://github.com/im-anishraj/arnio/blob/main/docs/preview-benchmarks.md) before estimating memory for larger frames.

## Quick Start

```python
import arnio as ar
import pandas as pd

df = pd.DataFrame({
    "email": ["alice@example.com", "not-an-email", None],
    "age": [25, -5, 200],
    "name": ["Alice", "Bob", "Charlie"],
})

# Profile the data
report = ar.profile(df)
print(report.quality_score)  # 0–100

# Validate — check against a schema
schema = ar.Schema({
    "email": ar.Email(nullable=False),
    "age": ar.Int(min=0, max=150),
    "name": ar.String(min_length=1),
})
result = ar.validate(df, schema)
print(result.passed)   # False
print(result.issues)   # Structured list of issues

# Clean — declarative cleaning pipeline
cleaned = ar.clean(df, [
    "strip_whitespace",
    "drop_duplicates",
    ("normalize_case", {"case": "lower"}),
])

# Review suggested operations
suggestions = ar.suggest(df)
```

## Command line

**Requires Arnio 2.2+.** After installation, run these commands in the same environment.

```bash
arnio --version
arnio -v
arnio --help
arnio steps
arnio info
```

Both version flags print the same version. Running `arnio` without arguments
shows help. Use `arnio steps` to find cleaning operations by name and see a
short description of each. A new shell process sees the built-in steps.
Use `ar.list_steps()` inside your application to include its custom registrations.

`arnio info` reports the Arnio, Python, pandas and optional PyYAML versions,
the operating system and the number of steps. For scripts, `arnio steps --json`
returns an array of names and `arnio info --json` returns an object. A missing
PyYAML installation appears as `null` in JSON.

If your shell cannot find `arnio`, run `python -m arnio --help` or
`python -m arnio info` with the same interpreter you used to install the package.

## Three Core Verbs

| Verb         | Function                  | Purpose                                      |
| ------------ | ------------------------- | -------------------------------------------- |
| **Validate** | `ar.validate(df, schema)` | Check if data matches a contract             |
| **Clean**    | `ar.clean(df, steps)`     | Apply declarative cleaning operations        |
| **Profile**  | `ar.profile(df)`          | Measure data quality with scores and metrics |

## Schema Definition

Two ways to define the same schema:

```python
# Dict-based (dynamic, config-driven)
schema = ar.Schema({
    "email": ar.Email(nullable=False),
    "age": ar.Int(min=0, max=150),
    "name": ar.String(min_length=1),
})

# Class-based (IDE-friendly, inheritable)
class Customers(ar.Schema):
    email = ar.Email(nullable=False)
    age = ar.Int(min=0, max=150)
    name = ar.String(min_length=1)
```

### Available Field Types

| Type             | Description                            |
| ---------------- | -------------------------------------- |
| `ar.Int`         | Integer with optional min/max          |
| `ar.Float`       | Float with optional min/max            |
| `ar.String`      | String with optional length/pattern    |
| `ar.Bool`        | Boolean                                |
| `ar.Date`        | Date string with format validation     |
| `ar.DateTime`    | DateTime string with format validation |
| `ar.Email`       | Email address                          |
| `ar.URL`         | HTTP/HTTPS URL                         |
| `ar.PhoneNumber` | Phone number                           |
| `ar.IPAddress`   | IPv4 or IPv6 address                   |
| `ar.UUID`        | UUID string                            |
| `ar.Regex`       | Custom regex pattern                   |

## Cleaning Pipeline

```python
# One-shot cleaning
cleaned = ar.clean(df, [
    "strip_whitespace",
    "drop_duplicates",
    ("fill_nulls", {"column": "email", "value": "unknown"}),
    "slugify_column_names",
])

# Reusable pipeline
pipe = ar.Pipeline([
    "strip_whitespace",
    "drop_duplicates",
    ("normalize_case", {"case": "lower"}),
])
cleaned = pipe.run(df)

# Save/load for version control (install arnio[yaml] for PyYAML)
yaml_str = pipe.to_yaml()
pipe = ar.Pipeline.from_yaml(yaml_str)
```

## Quality Gates (CI/CD)

```python
# The quick start intentionally includes invalid records.
try:
    ar.check(df, schema)
except ar.ValidationError as exc:
    print(len(exc.issues))  # re-raise to fail a CI job
```

## pandas Accessor

```python
import arnio  # Registers the accessor

df.arnio.profile()
df.arnio.validate(schema)
df.arnio.clean(["strip_whitespace"])
df.arnio.suggest()
df.arnio.is_valid(schema)  # Returns bool
```

## Works With

- **pandas** DataFrames (primary)
- **dict** and **list of dicts** for validation, profiling and cleaning through pandas

## Upgrading from 2.0.0

- `Issue.row_index` is a zero-based position for value-level errors. Read the
  corresponding label with `df.index[issue.row_index]`. Previously some integer
  labels were returned directly and other labels could fail validation.
- A capped report prioritizes errors over warnings. With `max_errors=0`,
  inspect `passed` and `errors_hidden` even if no issues are displayed.
- `Int` rejects fractions, non-finite numbers and invalid integer text even
  without bounds. `Float` rejects non-finite numbers. Nullability is separate.
- For whitespace, case and missing-token steps, `columns=[]` selects nothing.
  Unknown names are rejected. Case and whitespace edits preserve other types
  in mixed object columns.

## What Arnio Does NOT Do

Arnio stays in its lane. It does not:

- Query or filter data (use pandas/Polars)
- Perform analytics (use pandas/Polars/DuckDB)
- Do feature engineering (use scikit-learn)
- Create visualizations (use matplotlib/Plotly)
- Manage file formats (use PyArrow)

## License

[MIT](https://github.com/im-anishraj/arnio/blob/main/LICENSE) — Anish Raj

