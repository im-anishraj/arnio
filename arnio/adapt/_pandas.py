"""pandas DataFrame adapter — implements DataFrameAdapter for pd.DataFrame."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

import numpy as np
import pandas as pd

from arnio.adapt._protocol import NumericStats, StringLengthStats


def _is_string_dtype(series: pd.Series) -> bool:
    """Check if a pandas Series has string-like dtype (works with pandas 2.x and 3.x)."""
    dtype = series.dtype
    dtype_str = str(dtype).lower()
    return (
        dtype.name == "object"
        or dtype.kind in ("U", "S")
        or "string" in dtype_str
        or dtype_str == "str"
    )

# Default tokens treated as missing values by standardize_missing.
_DEFAULT_MISSING_TOKENS: frozenset[str] = frozenset({
    "", "n/a", "N/A", "na", "NA", "nan", "NaN", "NAN",
    "null", "NULL", "none", "None", "NONE",
    "-", "--", ".", "?", "missing", "MISSING",
    "undefined", "UNDEFINED", "#N/A", "#NA", "#REF!",
    "not available", "Not Available",
})


class PandasAdapter:
    """DataFrameAdapter implementation for pandas DataFrames.

    Mutators work in place. Public cleaning starts from working_copy().
    """

    __slots__ = ("_df",)

    def __init__(self, df: pd.DataFrame) -> None:
        self._df = df

    # -- Identity & metadata ------------------------------------------------

    def column_names(self) -> list[str]:
        return list(self._df.columns)

    def row_count(self) -> int:
        return len(self._df)

    def column_dtype(self, column: str) -> str:
        dtype = self._df[column].dtype
        kind = dtype.kind

        mapping: dict[str, str] = {
            "i": "int64",
            "u": "int64",
            "f": "float64",
            "b": "bool",
            "M": "datetime",
            "U": "string",
            "S": "string",
        }

        if kind in mapping:
            return mapping[kind]

        # pandas StringDtype, nullable integer, etc.
        dtype_str = str(dtype).lower()
        if "int" in dtype_str:
            return "int64"
        if "float" in dtype_str:
            return "float64"
        if "bool" in dtype_str:
            return "bool"
        if "string" in dtype_str or dtype_str == "str":
            return "string"
        if "datetime" in dtype_str:
            return "datetime"
        if dtype_str == "object":
            return "object"

        return str(dtype)

    # -- Null analysis ------------------------------------------------------

    def null_count(self, column: str) -> int:
        return int(self._df[column].isna().sum())

    # -- Uniqueness ---------------------------------------------------------

    def unique_count(self, column: str) -> int:
        return int(self._df[column].nunique(dropna=True))

    def duplicate_count(self) -> int:
        return int(self._df.duplicated().sum())

    # -- Value inspection ---------------------------------------------------

    def value_counts(self, column: str, *, top_n: int = 10) -> dict[Any, int]:
        counts = self._df[column].value_counts(dropna=True).head(top_n)
        return dict(zip(counts.index.tolist(), counts.values.tolist(), strict=False))

    def values_in_set(self, column: str, allowed: set[Any]) -> int:
        series = self._df[column].dropna()
        # Older pandas versions promote integers to floats during isin().
        # Force object comparison on both sides near a precision boundary.
        if series.dtype.kind in "iuf" and any(
            isinstance(v, (int, float, np.integer, np.floating))
            and (v >= 2**53 or v <= -(2**53))
            for v in allowed
        ):
            exact = pd.Index(list(allowed), dtype=object)
            return int(series.astype(object).isin(exact).sum())
        return int(series.isin(allowed).sum())

    def regex_match_count(self, column: str, pattern: str) -> int:
        series = self._df[column].dropna().astype(str)
        return int(series.str.fullmatch(pattern).sum())

    def column_values(self, column: str) -> list[Any]:
        return self._df[column].tolist()  # type: ignore[no-any-return]

    def check_per_value(
        self, column: str, field_def: Any, max_issues: int | None = None
    ) -> list[Any]:
        """Return failures by source position, regardless of index labels."""
        import arnio.schema as schema
        from arnio.validate._result import Issue

        if max_issues is not None and max_issues <= 0:
            return []
        # Keep the original positions when missing values are excluded.
        series = self._df[column].copy(deep=False)
        series.index = pd.RangeIndex(len(series))
        valid = series.dropna()
        issues: list[Issue] = []
        if valid.empty:
            return issues

        def record(pos: int, value: Any, message: str) -> None:
            issues.append(
                Issue(
                    column=column,
                    rule="value_validation",
                    message=message,
                    severity=field_def.severity,
                    row_index=pos,
                    value=value,
                )
            )

        def report(failures: pd.Series, message: str, *, include_value: bool = False) -> None:
            positions = failures[failures].index
            if max_issues is not None:
                positions = positions[: max(0, max_issues - len(issues))]
            for pos, value in zip(positions.tolist(), series.iloc[positions], strict=True):
                # Keep user patterns literal, including {n} and {n,m} quantifiers.
                detail = f"Value {value} {message}" if include_value else message
                record(pos, value, detail)

        kind = type(field_def)
        if kind in (schema.Int, schema.Float) and valid.dtype.kind in "iufb":
            if valid.dtype.kind == "f":
                # After dropna there is no mask to preserve. Widen narrow
                # floats and use NumPy's modulo even for Arrow-backed data.
                if valid.dtype != np.dtype("float64"):
                    valid = valid.astype("float64")
                finite = ~valid.isin([float("inf"), float("-inf")])
                report(~finite, "is not finite", include_value=True)
                valid = valid[finite]
                if kind is schema.Int:
                    integral = (valid % 1) == 0
                    report(~integral, "is not an integer", include_value=True)
                    valid = valid[integral]
            # NumPy can round a large integer in a mixed comparison. Arrow
            # can overflow converting an unsigned bound to a signed scalar.
            bounds = (field_def.min, field_def.max)
            if any(bound is not None and abs(bound) >= 2**53 for bound in bounds):
                valid = valid.astype(object)
            if field_def.min is not None:
                report(valid < field_def.min, f"is less than minimum {field_def.min}", include_value=True)
            if field_def.max is not None:
                report(valid > field_def.max, f"is greater than maximum {field_def.max}", include_value=True)
            return issues

        if kind in (schema.String, schema.Regex, schema.Email, schema.URL, schema.PhoneNumber):
            pattern = getattr(field_def, "pattern", None)
            min_length = getattr(field_def, "min_length", None)
            max_length = getattr(field_def, "max_length", None)
            if pattern is None and min_length is None and max_length is None:
                return issues
            # Use Python regex semantics even for Arrow-backed strings.
            strings = valid.astype(str).astype(object)
            if min_length is not None or max_length is not None:
                lengths = strings.str.len()
                if min_length is not None:
                    report(lengths < min_length, f"String length is less than minimum {min_length}")
                if max_length is not None:
                    report(lengths > max_length, f"String length is greater than maximum {max_length}")
            if pattern is not None:
                message = (
                    f"String does not match pattern {pattern!r}"
                    if kind in (schema.String, schema.Regex)
                    else "Value does not match required format"
                )
                report(~strings.str.fullmatch(pattern), message)
            return issues

        # Preserve exact integers in mixed columns and honor custom validators.
        for pos, value in zip(valid.index.tolist(), valid, strict=True):
            if max_issues is not None and len(issues) >= max_issues:
                break
            message = field_def.validate_value(value)
            if message:
                record(pos, value, message)
        return issues

    # -- Numeric statistics -------------------------------------------------

    def numeric_stats(self, column: str) -> NumericStats:
        series = self._df[column].dropna()
        # pandas 1.5 cannot describe an empty nullable Float64 series.
        if series.empty:
            return NumericStats(
                min=0.0, max=0.0, mean=0.0, std=0.0, q1=0.0, median=0.0, q3=0.0
            )
        # Interpolation between infinities can produce undefined quantiles.
        # Preserve those as missing statistics instead of reporting zero.
        with np.errstate(invalid="ignore"):
            desc = series.describe()
        nonfinite = math.isinf(desc["min"]) or math.isinf(desc["max"])

        def _to_float(val: Any, default: float = 0.0) -> float:
            if pd.isna(val):
                return float("nan") if nonfinite else default
            return float(val)

        return NumericStats(
            min=_to_float(desc.get("min")),
            max=_to_float(desc.get("max")),
            mean=_to_float(desc.get("mean")),
            std=_to_float(desc.get("std")),
            q1=_to_float(desc.get("25%")),
            median=_to_float(desc.get("50%")),
            q3=_to_float(desc.get("75%")),
        )

    # -- String statistics --------------------------------------------------

    def string_lengths(self, column: str) -> StringLengthStats:
        lengths = self._df[column].dropna().astype(str).str.len()
        if lengths.empty:
            return StringLengthStats(min_length=0, max_length=0, mean_length=0.0)
        return StringLengthStats(
            min_length=int(lengths.min()),
            max_length=int(lengths.max()),
            mean_length=float(lengths.mean()),
        )

    # -- Sampling -----------------------------------------------------------

    def sample(self, n: int) -> PandasAdapter:
        actual_n = min(n, len(self._df))
        if actual_n == 0:
            return PandasAdapter(self._df.head(0))
        return PandasAdapter(self._df.sample(n=actual_n, random_state=42))

    def working_copy(self) -> PandasAdapter:
        return PandasAdapter(self._df.copy())

    # -- Mutating operations (mutate in-place and return self) --------------

    def _text_columns(self, columns: list[str] | None) -> list[str]:
        if isinstance(columns, str):
            raise TypeError("Pass column names as a list")
        if columns is not None and len(columns) == 0:
            return []
        if not self._df.columns.is_unique:
            raise ValueError("Text edits require unique column names")
        if columns is None:
            return self.column_names()
        missing = [name for name in columns if name not in self._df.columns]
        if missing:
            raise KeyError(f"Unknown text columns {missing!r}")
        return columns

    def _edit_text(self, column: str, action: str) -> None:
        values = self._df[column]
        if values.dtype == object:
            # Series.str would silently turn non-strings into missing values.
            fn = getattr(str, action)
            updated = [fn(v) if isinstance(v, str) else v for v in values]
            self._df[column] = pd.Series(updated, index=values.index, dtype=object)
        else:
            self._df[column] = getattr(values.str, action)()

    def strip_whitespace(self, columns: list[str] | None = None) -> PandasAdapter:
        cols = self._text_columns(columns)
        for col in cols:
            if col in self._df.columns and _is_string_dtype(self._df[col]):
                self._edit_text(col, "strip")
        return self

    def normalize_case(
        self, columns: list[str] | None = None, *, case: str = "lower"
    ) -> PandasAdapter:
        cols = self._text_columns(columns)

        if case not in {"lower", "upper", "title"}:
            raise ValueError(f"case must be 'lower', 'upper', or 'title', got {case!r}")

        for col in cols:
            if col in self._df.columns and _is_string_dtype(self._df[col]):
                self._edit_text(col, case)
        return self

    def drop_duplicates(self) -> PandasAdapter:
        self._df = self._df.drop_duplicates().reset_index(drop=True)
        return self

    def drop_nulls(
        self,
        columns: list[str] | None = None,
        *,
        how: str = "any",
    ) -> PandasAdapter:
        self._df = self._df.dropna(subset=columns, how=how).reset_index(drop=True)  # type: ignore
        return self

    def fill_nulls(self, column: str, value: Any) -> PandasAdapter:
        self._df[column] = self._df[column].fillna(value)
        return self

    def rename_columns(self, mapping: dict[str, str]) -> PandasAdapter:
        self._df = self._df.rename(columns=mapping)
        return self

    def drop_columns(self, columns: list[str]) -> PandasAdapter:
        existing = [c for c in columns if c in self._df.columns]
        self._df = self._df.drop(columns=existing)
        return self

    def cast_column(self, column: str, dtype: str) -> PandasAdapter:
        self._df[column] = self._df[column].astype(dtype)  # type: ignore
        return self

    def replace_values(self, column: str, mapping: dict[Any, Any]) -> PandasAdapter:
        self._df[column] = self._df[column].replace(mapping)
        return self

    def slugify_column_names(self) -> PandasAdapter:
        def _slugify(name: str) -> str:
            # Normalize unicode to ASCII-compatible form
            name = unicodedata.normalize("NFKD", name)
            name = name.encode("ascii", "ignore").decode("ascii")
            # Replace non-alphanumeric with underscores
            name = re.sub(r"[^a-zA-Z0-9]+", "_", name)
            # Strip leading/trailing underscores and collapse doubles
            name = re.sub(r"_+", "_", name).strip("_")
            return name.lower()

        mapping = {col: _slugify(col) for col in self._df.columns}
        return self.rename_columns(mapping)

    def standardize_missing(
        self,
        tokens: set[str] | None = None,
        columns: list[str] | None = None,
    ) -> PandasAdapter:
        token_set = tokens if tokens is not None else _DEFAULT_MISSING_TOKENS
        cols = self._text_columns(columns)
        for col in cols:
            if col in self._df.columns and _is_string_dtype(self._df[col]):
                mask = self._df[col].isin(token_set)
                self._df.loc[mask, col] = None
        return self

    # -- Unwrap -------------------------------------------------------------

    def unwrap(self) -> pd.DataFrame:
        return self._df

    # -- Repr ---------------------------------------------------------------

    def __repr__(self) -> str:
        return f"PandasAdapter({self.row_count()} rows, {len(self.column_names())} columns)"
