# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Compatible updates in the 2.6 series increment the patch number.

## [Unreleased]

### Fixed

- `slugify_column_names` and `rename_columns` now raise an error when different columns would end up with the same name. DataFrames previously came back with duplicate columns.
- `Date` and `DateTime` fields now accept native date values and datetime64 columns. `Date` previously rejected every value in a datetime64 column, and `DateTime` rejected fractional seconds, time zones and custom formats. `Date` still reports values that have a time of day.

## [2.6.1] — 2026-12-26

### Added

- Preview joins on multiple shared key columns. Specify left-side edits by column and check the full key for collisions, reassignments, missing matches and row expansion.
- Use `plan.diagnostics()` to locate duplicate keys, extra matches, null matches and unmatched rows by position. Reports show the first changed match and sample unmatched positions.
- Require every row on the left, right or both sides to match with `require_match`. The default keeps unmatched rows subject to review.
- Inspect per-side match rates and counts with `plan.coverage`. Opt into coverage in aggregate exports with `include_coverage=True`. Default JSON fields stay unchanged.
- Measure the original amount on unmatched left rows with `plan.totals[name].unmatched` for each protected numeric column.
- Pass `exclude_columns` to `profile` and `suggest`, including the pandas accessor, to omit selected columns from metrics and exports. Duplicate checks still compare full rows.

## [2.6.0] — 2026-12-15

### Added

- Learn a versioned, editable data contract with `ar.learn` or `df.arnio.learn` and check subsequent snapshots with `ar.guard`. Store contracts locally as JSON or optional YAML.
- Protect fields by key, allow new records, flag removals and calculate the original amounts on affected records once per key.
- Configure thresholds for row count, missing rates, means and distributions. Use `arnio learn` and `arnio guard` for UTF-8 CSV files, CI exit codes and aggregate JSON or offline HTML reports.

### Changed

- Adopted the Apache License 2.0 for Arnio and new contributions. Both the wheel and source archive include the original MIT notice in `NOTICE.txt`. Existing MIT releases keep their original terms.

## [2.5.0] — 2026-12-14

### Added

- Diagnose pandas data with `arnio.doctor(df)` or `df.arnio.doctor()`. Review key conflicts, email formatting, mixed numeric text, potential outliers and measured memory savings without editing the source.
- Run `arnio doctor file.csv` for terminal, JSON or interactive offline HTML reports. Use `--fail-on-error` in automated checks.
- Run `arnio demo` to clean fictional orders, catch a wrong-customer join and verify the corrected match. The demo supports `--no-input` and `--json`.
- Show a daily update notice in interactive terminals when a newer compatible stable release is available on PyPI. Set `ARNIO_DISABLE_UPDATE_CHECK=1` to opt out.
- Check on demand with `arnio update-check`, `arnio update-check --json` or `arnio.check_for_updates()`. The checker uses `packaging` to compare versions and filter incompatible releases.

## [2.4.0] — 2026-12-14

### Performance

- Forecast joins with dense integer counts, indexed lookups or shared key codes. Fully matched integer left joins can gather the right columns directly. Previews still detect stale inputs, verify row counts and protect exact totals.
- Combine compatible trim and case steps, reuse repeated labels and use ASCII kernels for eligible Arrow columns after checking every string. Cleaning previews still report edits for each step separately.
- Detect duplicate rows using exact codes for eligible integer and repeated string columns. Validate common numeric ranges with fewer scans while retaining detailed failures.

### Benchmarks

- Added a [reproducible comparison with pandas](https://github.com/im-anishraj/arnio/blob/v2.4.0/docs/performance.md) covering 12 workloads at two sizes and a protected join on 2,964,624 taxi trips. The report includes timings, peak memory, raw samples and the two comparisons that changed winners between runs.

## [2.3.0] — 2026-12-13

### Added

- Preview single-key joins with `preview_merge`. Detect changed customer matches, null matches and unexpected row multiplication before allocating the joined table.
- Protect cleaning steps with `preserve_sum`, `preserve_unique`, `no_new_nulls` and `max_row_loss`.
- Compare imports by key with `diff` and review findings with `inspect`. Both include offline HTML and JSON reports and pandas accessor methods.
- Check, inspect and compare local CSV files from the CLI. Use the included composite GitHub Action to run checks in CI.

### Fixed

- Preserve large integer IDs in records with missing values. Keep empty records when dropping the last column and reject duplicate names before converting a table to records.
- Compare large numbers accurately in bounds and allowed sets. Support integer checks on Arrow-backed floats, nullable booleans and string casts that preserve missing values. Phone numbers now require a digit.
- Preserve numeric, boolean and null replacement keys in pipeline JSON. Recreate older JSON pipelines from the original mapping if a key was converted to text. String-only mappings keep their existing format.
- Reject stale previews after changes to time zones, daylight-saving folds or category order. Isolate built-in pipeline parameters from edits to the original or exported dictionaries.
- Round-trip base fields in saved schemas. Schema equality and `diff_schemas` now cover `strict` and `allow_extra`. Read `policy_changes` for these differences.
- Preserve distinct frequency labels in profiles and reject duplicate column names. Reports keep Markdown rows intact and use valid JSON for non-finite values. Undefined statistics serialize as `null`.
- Mark missing fill values in suggestions with `required_params`. Clarify that cleaning a dictionary of columns returns a list of records.

## [2.2.0]

- Preview a built-in pandas cleaning pipeline with `arnio.preview`. Inspect changed and removed rows by original position, even after a filter resets the index.
- Protect a text ID column with `key="id"`. Newly merged IDs block application. Review row or column removals, index resets, new duplicates, new missing values and dtype changes before confirming. A preview keeps input and output snapshots in memory.
- Use `summary()` for aggregate counts and `report()` for a readable summary. See the [guide](docs/cleaning-preview.md) and [benchmark limitations](docs/preview-benchmarks.md).
- Run `arnio --version`, `arnio -v`, `arnio --help`, `arnio steps` or `arnio info`. The last two support `--json`. Use `python -m arnio` with the same arguments.
- Existing `clean` and `preview_keys` calls keep their current behavior. The full cleaning preview is opt-in.

## [2.1.0]

- Preview text key edits with `preview_keys`. Detect new collisions, identify the first operation responsible and block conflicting edits.
- Report value errors by zero-based row position, including on duplicate or non-numeric indexes. Use `df.index[issue.row_index]` to retrieve the original label.
- Keep validation failures visible when limiting the issue count. Check `passed` and `errors_hidden` even when `max_errors=0`.
- Reject fractional integers and non-finite numbers consistently. Handle braces in regex diagnostics.
- Preserve non-string values when applying text cleaning steps to mixed columns. For text edits, an empty column list selects nothing and unknown columns produce an error.
- Test source distributions, installed wheels, website examples and the original 2.0.0 package independently.

## [2.0.0] — 2026-07-15

### 🔥 Breaking Changes

Complete architecture rewrite. No backwards compatibility with v1.x.

- Removed C++ extension (`_arnio_cpp`)
- Removed ArFrame container class
- Removed monolithic API — replaced with focused subsystems
- Removed `scikit-build-core` — now a pure Python package (`hatchling`)

### ✨ Added

- **Schema system** — class-based and dict-based schema definition
  - 12 built-in field types: `Int`, `Float`, `String`, `Bool`, `Date`, `DateTime`
  - 6 semantic types: `Email`, `URL`, `PhoneNumber`, `IPAddress`, `UUID`, `Regex`
  - Schema inference: `ar.infer_schema(df)`
  - Schema diff: `ar.diff_schemas(a, b)`
  - Schema serialization: JSON and YAML
- **Validation engine** — `ar.validate(df, schema)` returns structured results
  - Rich `ValidationResult` with `.to_dict()`, `.to_json()`, `.to_html()`, `.to_markdown()`, `.to_pandas()`
  - Never raises on bad data — always returns results
  - Per-value semantic validation (email format, URL format, etc.)
  - Constraint validation: nullable, unique, min/max, allowed values, patterns
- **Profiling engine** — `ar.profile(df)` returns comprehensive quality report
  - Quality score (0–100) based on completeness, uniqueness, consistency, validity
  - Per-column statistics: null rate, unique ratio, value counts, numeric stats, string lengths
  - Quality warnings: all_null, high_null_rate, constant, high_cardinality
- **Cleaning engine** — `ar.clean(df, steps)` applies declarative cleaning
  - 11 built-in cleaning steps
  - Custom step registration: `ar.register_step("name", fn)`
  - Reusable `Pipeline` class with JSON/YAML serialization
  - Type-preserving: pandas in → pandas out, dicts in → dicts out
- **Suggest engine** — `ar.suggest(df)` auto-suggests cleaning steps
  - Profile-driven recommendations with confidence scores
- **Quality gates** — `ar.check(df, schema)` for CI/CD assertions
- **Adapter layer** — protocol-based DataFrame abstraction
  - `PandasAdapter` — full pandas support
  - `DictAdapter` — dict/list-of-dicts support
- **pandas accessor** — `df.arnio.validate()`, `.profile()`, `.clean()`, `.suggest()`
- PEP 561 typed package (`py.typed`)

### 🏗 Architecture

- Pure Python — no C++ dependencies, no binary builds
- Protocol-based adapter pattern — engines never touch raw DataFrames
- Layered design: Public API → Engines → Adapters → Data
- Frozen dataclasses for field types — immutable, hashable, serializable
- Thread-safe step registry with `register_step()` / `unregister_step()`

## [1.x] — Legacy

See the [native V1 changelog](https://github.com/im-anishraj/arnio/blob/legacy/native-v1/CHANGELOG.md) for earlier releases.

