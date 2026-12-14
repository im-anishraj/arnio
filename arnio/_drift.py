"""Learn bounded distributions and score new values against the original buckets."""

from __future__ import annotations

import hashlib
import math
import statistics
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from arnio._contract import _Column, _is_id

if TYPE_CHECKING:
    from typing import Any


def _validate_frame(frame: pd.DataFrame) -> None:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("Expected a pandas DataFrame")
    if (
        frame.shape[1] == 0
        or not frame.columns.is_unique
        or not all(isinstance(c, str) and c.strip() for c in frame.columns)
    ):
        raise ValueError("Guard requires unique, nonblank string column names")


def _kind(values: pd.Series) -> str:
    dtype = values.dtype
    if isinstance(dtype, pd.CategoricalDtype):
        return _kind(values.astype(object))
    if isinstance(dtype, pd.StringDtype):
        return "text"
    native = {
        "i": "integer",
        "u": "integer",
        "f": "number",
        "b": "boolean",
        "M": "datetime",
        "m": "timedelta",
        "U": "text",
    }
    if dtype.kind in native:
        return native[dtype.kind]
    inferred = pd.api.types.infer_dtype(values, skipna=True)
    return {
        "string": "text",
        "integer": "integer",
        "floating": "number",
        "mixed-integer-float": "number",
        "decimal": "number",
        "date": "date",
        "datetime": "datetime",
        "timedelta": "timedelta",
        "boolean": "boolean",
        "empty": "empty",
    }.get(inferred, "unsupported")


def _numeric(values: pd.Series, text: bool) -> np.ndarray:
    if text:
        values = pd.to_numeric(values, errors="coerce")
    try:
        return values.to_numpy(dtype=np.float64, na_value=np.nan)
    except OverflowError:
        raise ValueError(
            f"Measurement outside the supported range in {values.name!r}"
        ) from None


def _digest(label: Any) -> str:
    return hashlib.sha256(str(label).encode("utf-8")).hexdigest()


def _categories(
    values: pd.Series, bins: tuple[Any, ...] | None
) -> tuple[tuple[Any, ...], tuple[int, ...]]:
    # Avoid allocating a frequency table for free text or unique identifiers.
    if bins is None and values.iloc[:256].nunique() > 64:
        return (), ()
    freq = values.value_counts(sort=False)
    freq = freq[freq > 0]
    if bins is None and len(freq) > 64:
        return (), ()
    if bins is None:
        lookup = {_digest(label): int(n) for label, n in freq.items()}
        bins = tuple(sorted(lookup))
    else:
        wanted = set(bins)
        lookup = {
            digest: int(n)
            for label, n in freq.items()
            if (digest := _digest(label)) in wanted
        }
    counts = tuple(lookup.get(k, 0) for k in bins)
    return bins, (*counts, len(values) - sum(counts))


def _histogram(x: np.ndarray, bins: tuple[Any, ...]) -> tuple[int, ...]:
    # Separate both tails, including a value below a constant baseline.
    codes = np.searchsorted(bins, x, side="left") + 1
    codes[x < bins[0]] = 0
    return tuple(np.bincount(codes, minlength=len(bins) + 2).tolist())


def _profile(
    series: pd.Series, key: str | None, reference: _Column | None = None
) -> _Column:
    name = str(series.name)
    missing = int(series.isna().sum())
    if missing == len(series):
        return _Column(name, "empty", missing)
    values = series.dropna() if missing else series
    kind = _kind(values)
    if kind == "unsupported":
        raise ValueError(f"Mixed or unsupported values in {name!r}")
    if name == key or _is_id(name):
        return _Column(name, kind, missing)
    # Keep the actual strings (especially keys and zero-padded codes) intact.
    if (
        kind == "text"
        and (reference is None or reference.kind == "numeric_text")
        and values.iloc[:32].str.match(r"^\s*[+-]?[0-9.]").all()
        and not values.str.match(r"^\s*0[0-9]").any()
    ):
        parsed = _numeric(values, True)
        if np.isfinite(parsed).all():
            kind = "numeric_text"
        elif reference is not None:
            raise ValueError(f"Invalid numeric text in {name!r}")
    if reference is not None and kind != reference.kind:
        return _Column(name, kind, missing)
    if kind in ("integer", "number", "numeric_text"):
        x = parsed if kind == "numeric_text" else _numeric(values, False)
        if not np.isfinite(x).all():
            raise ValueError(f"Nonfinite numbers in {name!r}")
        # Quarter points from actual observations, independent of row order.
        if reference is None:
            positions = np.linspace(0, len(x) - 1, 5, dtype=int)
            bins = tuple(np.unique(np.partition(x, positions)[positions]).tolist())
        else:
            bins = reference.bins
        # For small integers the sum is exact in binary64. Compensated
        # summation otherwise prevents a reorder from manufacturing drift.
        if (
            kind == "integer"
            and max(abs(float(x.min())), abs(float(x.max()))) * len(x) < 2**53
        ):
            mean = float(np.mean(x))
        else:
            try:
                mean = math.fsum(x.tolist()) / len(x)
            except OverflowError:
                # A finite mean can have an unrepresentable intermediate sum.
                mean = statistics.mean(x.tolist())
        return _Column(name, kind, missing, mean, bins, _histogram(x, bins))
    if kind in ("text", "boolean") and (reference is None or reference.bins):
        bins, counts = _categories(values, reference.bins if reference else None)
        return _Column(name, kind, missing, bins=bins, counts=counts)
    return _Column(name, kind, missing)


def _distance(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    """Total variation distance. Use integer counts until the final division."""
    n, m = sum(a), sum(b)
    return sum(abs(x * m - y * n) for x, y in zip(a, b, strict=True)) / (2 * n * m)
