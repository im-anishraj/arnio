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


def _repeated_text(values: pd.Series) -> bool:
    # Sampling only chooses the algorithm. Never infer correctness or the
    # full vocabulary from a sample. Mixed object cells may be unhashable.
    typed = isinstance(values.dtype, pd.StringDtype)
    sample = values.iloc[:: max(1, len(values) // 1024)]
    return (
        (typed or pd.api.types.infer_dtype(sample, skipna=False) == "string")
        and int(sample.nunique()) <= len(sample) // 2
        and (typed or pd.api.types.infer_dtype(values, skipna=False) == "string")
    )


def _packed_duplicates(frame: pd.DataFrame) -> pd.Series | None:
    """Encode narrow integer and repeated string tuples without collisions."""
    if (
        len(frame) < 4096
        or not 2 <= len(frame.columns) <= 8
        or not frame.columns.is_unique
        or not all(
            (isinstance(d, np.dtype) and d.kind in "iu")
            or (isinstance(d, pd.StringDtype) and d.storage == "python")
            for d in frame.dtypes
        )
    ):
        return None
    bits = 0
    packed = np.zeros(len(frame), dtype=np.int64)
    for name in frame:
        column = frame[name]
        values = column.to_numpy(copy=False)
        if isinstance(column.dtype, pd.StringDtype):
            if not _repeated_text(column):
                return None
            # Encode the current values, including collisions after cleaning.
            # Missing values share code zero, distinct from the empty string.
            values, _ = pd.factorize(values)
            values += 1
        width = int(values.max()).bit_length()
        bits += width
        if bits > 63 or values.min() < 0:
            return None
        # Each column gets its own disjoint bits. All-zero columns need none.
        packed <<= width
        packed |= values.astype(np.int64, copy=False)
    duplicates: pd.Series = pd.Series(packed, index=frame.index).duplicated()
    return duplicates


def _dense_column(series: pd.Series) -> pd.Series:
    """Retain labels when a pandas operation requires a dense representation."""
    if isinstance(series.dtype, pd.SparseDtype):
        dense: pd.Series = pd.Series(series.to_numpy(), index=series.index, name=series.name)
        return dense
    return series


def _row_duplicates(frame: pd.DataFrame) -> pd.Series:
    # pandas 1.5 sends a single sparse column to a dense-only duplicate check.
    if len(frame.columns) == 1:
        column = frame[frame.columns[0]]
        if isinstance(column.dtype, pd.SparseDtype):
            return _dense_column(column).duplicated()
    packed = _packed_duplicates(frame)
    return frame.duplicated() if packed is None else packed


class _TextCache(dict[str, str]):
    """One bounded cache per object column, discarded after the transform."""

    def __init__(self, action: str, strip_first: bool) -> None:
        super().__init__()
        self.action = getattr(str, action)
        self.strip_first = strip_first

    def __missing__(self, key: str) -> str:
        if len(self) >= 8192:
            self.clear()  # The sample may have underestimated the vocabulary.
        value: str = self.action(str.strip(key) if self.strip_first else key)
        self[key] = value
        return value


# Arrow's ASCII whitespace kernel omits control codes 28 through 31.
# Match the Unicode trim used by pandas across the entire ASCII range.
_ASCII_SPACE = "".join(chr(i) for i in range(128) if chr(i).isspace())


def _ascii_strip_case(values: pd.Series, action: str) -> pd.Series | None:
    """Use single-byte kernels only when every non-null string is ASCII."""
    import pyarrow.compute as pc

    source = values.array.__arrow_array__()  # type: ignore[attr-defined]
    if not pc.all(pc.string_is_ascii(source)).as_py():
        return None
    convert = pc.ascii_lower if action == "lower" else pc.ascii_upper
    output = convert(pc.ascii_trim(source, characters=_ASCII_SPACE))
    result: pd.Series = pd.Series(output, dtype=values.dtype, index=values.index)
    return result


def _text_result(
    values: pd.Series, action: str, *, strip_first: bool = False
) -> pd.Series:
    """Edit a repeated vocabulary once, preserving the column's string backend."""
    dtype = values.dtype
    plain = isinstance(dtype, np.dtype) and dtype.kind == "O"
    typed = isinstance(dtype, pd.StringDtype)
    if (
        strip_first
        and typed
        and getattr(dtype, "storage", None) == "pyarrow"
        and action in ("lower", "upper")
        and len(values) >= 65_536
        and int(pd.__version__.split(".")[0]) >= 2
    ):
        ascii_result = _ascii_strip_case(values, action)
        if ascii_result is not None:
            return ascii_result
    if len(values) >= 4096 and (typed or plain) and _repeated_text(values):
        if plain:
            # The full-column check above excludes missing and mixed cells.
            # Stream references directly to the output without a codes array.
            cache = _TextCache(action, strip_first)
            raw = values.to_numpy(copy=False)
            data = np.fromiter(map(cache.__getitem__, raw), dtype=object, count=len(raw))
            strings: pd.Series = pd.Series(
                data, dtype=object, index=values.index, copy=False
            )
            return strings
        # Avoid rebuilding a full Python StringArray just to obtain the
        # codes. Keep Arrow buffers native. Both reserve -1 for nulls.
        source = (
            values.to_numpy(copy=False)
            if getattr(dtype, "storage", None) == "python"
            else values
        )
        codes, unique = pd.factorize(source)
        vocab = pd.Series(unique, dtype=dtype)
        if strip_first:
            vocab = vocab.str.strip()
        edited = getattr(vocab.str, action)()
        result: pd.Series = pd.Series(
            edited.array.take(codes, allow_fill=True),
            dtype=dtype,
            index=values.index,
        )
        return result
    if plain or (strip_first and typed and getattr(dtype, "storage", None) == "python"):
        # Preserve non-strings and different missing sentinels in object data.
        fn = getattr(str, action)
        raw = values.to_numpy(copy=False)
        if strip_first:
            items = [fn(str.strip(v)) if isinstance(v, str) else v for v in raw]
        else:
            items = [fn(v) if isinstance(v, str) else v for v in raw]
        text: pd.Series = pd.Series(items, index=values.index, dtype=dtype)
        return text
    if strip_first:
        values = values.str.strip()
    return getattr(values.str, action)()  # type: ignore[no-any-return]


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
        series = _dense_column(self._df[column])
        if isinstance(series.dtype, np.dtype) and series.dtype.kind in "iub":
            return 0
        return int(np.count_nonzero(series.isna().to_numpy()))

    # -- Uniqueness ---------------------------------------------------------

    def unique_count(self, column: str) -> int:
        return int(_dense_column(self._df[column]).nunique(dropna=True))

    def duplicate_count(self) -> int:
        return int(_row_duplicates(self._df).sum())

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

    def accepts_numeric(self, column: str, field: Any) -> bool:
        """Prove all the field's constraints or defer to the detailed checks."""
        import arnio.schema as schema

        kind = type(field)
        if (
            kind not in (schema.Int, schema.Float)
            or field.unique
            or field.allowed is not None
        ):
            return False
        source = self._df[column]
        dtype = source.dtype
        if not isinstance(dtype, np.dtype):
            return False
        floating = dtype.kind == "f" and dtype.itemsize <= 8 and kind is schema.Float
        if dtype.kind not in "iu" and not floating:
            return False
        values = source.to_numpy(copy=False)
        if not values.size:
            return True
        # A negative signed integer becomes larger than the signed maximum
        # when viewed as unsigned. One reduction can prove both bounds.
        if (
            dtype.kind == "i"
            and dtype.isnative
            and field.min == 0
            and field.max is not None
            and field.max <= np.iinfo(dtype.name).max
        ):
            unsigned = values.view(np.dtype(f"u{dtype.itemsize}"))
            return bool(unsigned.max().item() <= field.max)
        # Non-nullable floats propagate NaN to the extrema. Nullable floats
        # ignore NaN. Use Python scalars to keep integer comparisons exact.
        skipna = floating and field.nullable
        if floating or field.min is not None:
            low = (
                np.fmin.reduce(values, keepdims=True) if skipna else values.min()
            ).item()
            if floating and (math.isinf(low) or (not skipna and math.isnan(low))):
                return False
            if field.min is not None and low < field.min:
                return False
        if floating or field.max is not None:
            high = (
                np.fmax.reduce(values, keepdims=True) if skipna else values.max()
            ).item()
            if floating and math.isinf(high):
                return False
            if field.max is not None and high > field.max:
                return False
        return True

    def check_per_value(
        self, column: str, field_def: Any, max_issues: int | None = None
    ) -> list[Any]:
        """Return failures by source position, regardless of index labels."""
        import arnio.schema as schema
        from arnio.validate._result import Issue

        if max_issues is not None and max_issues <= 0:
            return []
        kind = type(field_def)
        source = self._df[column]
        # Keep the original positions when missing values are excluded.
        series = source.copy(deep=False)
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

        def report(
            failures: pd.Series, message: str, *, include_value: bool = False
        ) -> None:
            if not failures.any() or (
                max_issues is not None and len(issues) >= max_issues
            ):
                return
            positions = failures[failures].index
            if max_issues is not None:
                positions = positions[: max(0, max_issues - len(issues))]
            for pos, value in zip(
                positions.tolist(), series.iloc[positions], strict=True
            ):
                # Keep user patterns literal, including {n} and {n,m} quantifiers.
                detail = f"Value {value} {message}" if include_value else message
                record(pos, value, detail)

        if kind in (schema.Int, schema.Float) and valid.dtype.kind in "iufb":
            if valid.dtype.kind == "f":
                # After dropna there is no mask to preserve. Widen narrow
                # floats and use NumPy's modulo even for Arrow-backed data.
                if valid.dtype != np.dtype("float64"):
                    valid = valid.astype("float64")
                finite = np.isfinite(valid)
                if not finite.all():
                    report(~finite, "is not finite", include_value=True)
                    valid = valid[finite]
                if kind is schema.Int:
                    integral = valid == np.trunc(valid)
                    if not integral.all():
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

    def strip_whitespace(self, columns: list[str] | None = None) -> PandasAdapter:
        cols = self._text_columns(columns)
        for col in cols:
            if col in self._df.columns and _is_string_dtype(self._df[col]):
                self._df[col] = _text_result(self._df[col], "strip")
        return self

    def normalize_case(
        self,
        columns: list[str] | None = None,
        *,
        case: str = "lower",
        strip_first: bool = False,
    ) -> PandasAdapter:
        cols = self._text_columns(columns)

        if case not in {"lower", "upper", "title"}:
            raise ValueError(f"case must be 'lower', 'upper', or 'title', got {case!r}")

        for col in cols:
            if col in self._df.columns and _is_string_dtype(self._df[col]):
                self._df[col] = _text_result(
                    self._df[col], case, strip_first=strip_first
                )
        return self

    def drop_duplicates(self) -> PandasAdapter:
        if self._df.empty:
            self._df.index = pd.RangeIndex(len(self._df))
            return self
        packed = _packed_duplicates(self._df)
        if packed is None:
            self._df = self._df.drop_duplicates(ignore_index=True)
        else:
            self._df = self._df.iloc[~packed.to_numpy()]
            self._df.index = pd.RangeIndex(len(self._df))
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
