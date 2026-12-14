"""Compare two snapshots by unique identifiers, independent of row order."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from numbers import Integral
from typing import TYPE_CHECKING, Any

import pandas as pd

from arnio._matching import _key_column, _paired_keys
from arnio._protection import _total
from arnio._reporting import _page, _table
from arnio.clean._preview import _same_representation

if TYPE_CHECKING:
    from decimal import Decimal


@dataclass(frozen=True)
class ColumnDelta:
    """Changes on matched rows and aggregate statistics across the full inputs."""

    name: str
    before_dtype: str
    after_dtype: str
    dtype_changed: bool
    positions: tuple[tuple[int, int], ...] = field(repr=False)
    new_nulls: int
    filled_nulls: int
    distinct_before: int
    distinct_after: int
    total_before: Decimal | None
    total_after: Decimal | None
    distribution_shift: float | None

    def summary(self) -> dict[str, Any]:
        return {
            "column": self.name,
            "changed_cells": len(self.positions),
            "new_nulls": self.new_nulls,
            "filled_nulls": self.filled_nulls,
            "before_dtype": self.before_dtype,
            "after_dtype": self.after_dtype,
            "dtype_changed": self.dtype_changed,
            "distinct_before": self.distinct_before,
            "distinct_after": self.distinct_after,
            "total_before": str(self.total_before)
            if self.total_before is not None
            else None,
            "total_after": str(self.total_after)
            if self.total_after is not None
            else None,
            "distribution_shift": self.distribution_shift,
        }


@dataclass(frozen=True)
class DatasetDiff:
    """Row positions refer to iloc in the original snapshots."""

    added_positions: tuple[int, ...] = field(repr=False)
    removed_positions: tuple[int, ...] = field(repr=False)
    modified_positions: tuple[tuple[int, int], ...] = field(repr=False)
    added_columns: tuple[str, ...]
    removed_columns: tuple[str, ...]
    columns: tuple[ColumnDelta, ...] = field(repr=False)

    @property
    def is_identical(self) -> bool:
        return not (
            self.added_positions
            or self.removed_positions
            or self.modified_positions
            or self.added_columns
            or self.removed_columns
            or any(c.dtype_changed for c in self.columns)
        )

    def summary(self) -> dict[str, Any]:
        return {
            "identical": self.is_identical,
            "added": len(self.added_positions),
            "removed": len(self.removed_positions),
            "modified": len(self.modified_positions),
            "added_columns": list(self.added_columns),
            "removed_columns": list(self.removed_columns),
            "columns": [c.summary() for c in self.columns],
        }

    def to_json(self) -> str:
        return json.dumps(self.summary(), indent=2, allow_nan=False)

    def _headline(self) -> str:
        return (
            f"{len(self.added_positions):,} added · {len(self.removed_positions):,} removed · "
            f"{len(self.modified_positions):,} modified"
        )

    def report(self) -> str:
        lines = [self._headline()]
        if self.added_columns:
            lines.append(f"Added columns: {self.added_columns!r}")
        if self.removed_columns:
            lines.append(f"Removed columns: {self.removed_columns!r}")
        for c in self.columns:
            details = []
            if c.positions:
                details.append(
                    f"{len(c.positions)} changed, {c.new_nulls} new nulls, {c.filled_nulls} filled"
                )
            if c.dtype_changed:
                details.append(f"type changed ({c.before_dtype} -> {c.after_dtype})")
            if c.total_before != c.total_after:
                details.append(f"total {c.total_before} -> {c.total_after}")
            if c.distinct_before != c.distinct_after:
                details.append(f"distinct {c.distinct_before} -> {c.distinct_after}")
            if c.distribution_shift:
                details.append(f"distribution shift {c.distribution_shift:.1%}")
            if details:
                lines.append(f"{c.name!r}: " + ", ".join(details))
        return "\n".join(lines)

    def to_html(self) -> str:
        table = _table(
            (
                "Column",
                "Type",
                "Changed",
                "New nulls",
                "Filled",
                "Distinct",
                "Total",
                "Distribution shift",
            ),
            (
                (
                    c.name,
                    f"{c.before_dtype} → {c.after_dtype}"
                    if c.dtype_changed
                    else c.before_dtype,
                    len(c.positions),
                    c.new_nulls,
                    c.filled_nulls,
                    f"{c.distinct_before} → {c.distinct_after}",
                    "—"
                    if c.total_before is c.total_after is None
                    else f"{c.total_before} → {c.total_after}",
                    "—"
                    if c.distribution_shift is None
                    else f"{c.distribution_shift:.1%}",
                )
                for c in self.columns
            ),
        )
        schema = (
            _table(
                ("Change", "Column"),
                (
                    (label, column)
                    for label, names in (
                        ("Added", self.added_columns),
                        ("Removed", self.removed_columns),
                    )
                    for column in names
                ),
            )
            if self.added_columns or self.removed_columns
            else ""
        )
        return _page("Dataset comparison", self._headline(), schema + table)


def _shift(a: list[Any], b: list[Any]) -> float | None:
    """Total variation distance on observed values, with one missing bucket."""
    if not a or not b:
        return None
    left = Counter(None if pd.isna(v) else v for v in a)
    right = Counter(None if pd.isna(v) else v for v in b)
    # Scale counts first to avoid cancellation when proportions are equal.
    difference = sum(
        abs(left[k] * len(b) - right[k] * len(a)) for k in left.keys() | right.keys()
    )
    return difference / (2 * len(a) * len(b))


def _numeric_total(series: pd.Series) -> Decimal | None:
    if series.dtype.kind not in "iuf":
        return None
    try:
        return _total(series)
    except ValueError:
        return None


def _different(a: Any, b: Any) -> bool:
    if pd.isna(a) or pd.isna(b):
        return bool(pd.isna(a)) != bool(pd.isna(b))
    if isinstance(a, Integral) and not isinstance(a, bool):
        a = int(a)
    if isinstance(b, Integral) and not isinstance(b, bool):
        b = int(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return isinstance(a, bool) != isinstance(b, bool) or bool(a != b)
    return not _same_representation(a, b) or bool(a != b)


def diff(before: pd.DataFrame, after: pd.DataFrame, *, key: str) -> DatasetDiff:
    """Compare by one nonblank unique key. Ignore row order, index and column order.

    A changed key is a removal and an addition. Modified positions are
    (before, after) pairs. Aggregate totals include added and removed rows.
    """
    lhs, _ = _key_column(before, key)
    rhs, _ = _key_column(after, key)
    old, new = _paired_keys(lhs, rhs)
    for keys in (old, new):
        if any(v is None or (isinstance(v, str) and not v.strip()) for v in keys):
            raise ValueError("Comparison requires nonmissing, nonblank keys")
        if len(set(keys)) != len(keys):
            raise ValueError("Comparison requires unique keys in both tables")
    lookup = {v: i for i, v in enumerate(new)}
    seen = set(old)
    added = tuple(i for i, v in enumerate(new) if v not in seen)
    removed = tuple(i for i, v in enumerate(old) if v not in lookup)
    matched = [(i, lookup[v]) for i, v in enumerate(old) if v in lookup]
    modified: set[tuple[int, int]] = set()
    columns: list[ColumnDelta] = []
    for name in before.columns:
        if name not in after:
            continue
        left, right = before[name], after[name]
        a, b = left.tolist(), right.tolist()
        edits = tuple((i, j) for i, j in matched if _different(a[i], b[j]))
        modified.update(edits)
        dtype_changed = left.dtype != right.dtype
        if isinstance(left.dtype, pd.CategoricalDtype) and isinstance(
            right.dtype, pd.CategoricalDtype
        ):
            dtype_changed |= not left.cat.categories.identical(right.cat.categories)
        columns.append(
            ColumnDelta(
                name,
                str(left.dtype),
                str(right.dtype),
                bool(dtype_changed),
                edits,
                sum(bool(pd.isna(b[j])) for _, j in edits),
                sum(bool(pd.isna(a[i])) for i, _ in edits),
                int(left.nunique()),
                int(right.nunique()),
                _numeric_total(left) if name != key else None,
                _numeric_total(right) if name != key else None,
                _shift(a, b) if name != key else None,
            )
        )
    return DatasetDiff(
        added,
        removed,
        tuple(sorted(modified)),
        tuple(c for c in after.columns if c not in before),
        tuple(c for c in before.columns if c not in after),
        tuple(columns),
    )
