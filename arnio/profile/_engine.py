"""Profiling engine — core logic for ``ar.profile(data)``."""

from __future__ import annotations

import contextlib
from collections.abc import Sequence
from typing import Any

from arnio.adapt._detect import resolve_adapter
from arnio.profile._metrics import (
    compute_constant_column,
    compute_empty_string_count,
    compute_null_rate,
    compute_unique_ratio,
)
from arnio.profile._report import ColumnProfile, ProfileReport
from arnio.profile._suggest import _suggest_from_profiles


def profile(data: Any, *, exclude_columns: Sequence[str] | None = None) -> ProfileReport:
    """Profile data quality and return a comprehensive report.

    Computes per-column metrics (null rate, unique ratio, value counts,
    numeric stats, string lengths) and dataset-level metrics (quality score,
    duplicate count). Attaches cleaning suggestions.

    Args:
        data: Any supported data type (pandas DataFrame, list of dicts, etc.)
        exclude_columns: Skip these columns in metrics, reports and suggestions.
            Duplicate detection still compares complete rows.

    Returns:
        A ProfileReport with quality score, column profiles, and suggestions.
    """
    return _profile(data, include_details=True, exclude_columns=exclude_columns)


def _profile(
    data: Any, *, include_details: bool, exclude_columns: Sequence[str] | None = None
) -> ProfileReport:
    """Inspection only needs aggregate counts and the same quality score."""
    adapter = resolve_adapter(data)
    names = adapter.column_names()
    if len(set(names)) != len(names):
        raise ValueError("Duplicate column names make profiles ambiguous")
    if exclude_columns is not None:
        if (
            isinstance(exclude_columns, (str, bytes))
            or not isinstance(exclude_columns, Sequence)
            or not all(isinstance(name, str) for name in exclude_columns)
        ):
            raise TypeError("Pass exclude_columns as a sequence of column names")
        excluded = set(exclude_columns)
        unknown = excluded.difference(names)
        if unknown:
            raise ValueError(f"Unknown columns in exclude_columns: {sorted(unknown)!r}")
        names = [name for name in names if name not in excluded]
        if excluded and not names:
            raise ValueError("exclude_columns must leave at least one column to profile")
    columns: dict[str, ColumnProfile] = {}

    for col in names:
        dtype = adapter.column_dtype(col)
        null_count = adapter.null_count(col)
        null_rate = compute_null_rate(adapter, col)
        unique_count = adapter.unique_count(col)
        unique_ratio = compute_unique_ratio(adapter, col)
        top_values = adapter.value_counts(col, top_n=10) if include_details else {}
        is_constant = compute_constant_column(adapter, col)

        warnings: list[str] = []

        # Compute type-specific stats
        numeric_stats = None
        string_lengths = None
        empty_string_count = 0

        if include_details and dtype in ("int64", "float64"):
            with contextlib.suppress(Exception):
                numeric_stats = adapter.numeric_stats(col)

        if dtype in ("string", "object"):
            if include_details:
                with contextlib.suppress(Exception):
                    string_lengths = adapter.string_lengths(col)
            empty_string_count = compute_empty_string_count(adapter, col)

        # Detect quality warnings
        if null_rate == 1.0:
            warnings.append("all_null")
        elif null_rate > 0.5:
            warnings.append("high_null_rate")

        if is_constant and adapter.row_count() > 0:
            warnings.append("constant")

        row_count = adapter.row_count()
        if row_count > 0 and unique_ratio > 0.95 and unique_count > 50:
            warnings.append("high_cardinality")

        if empty_string_count > 0:
            warnings.append("has_empty_strings")

        columns[col] = ColumnProfile(
            name=col,
            dtype=dtype,
            null_count=null_count,
            null_rate=null_rate,
            unique_count=unique_count,
            unique_ratio=unique_ratio,
            top_values=top_values,
            numeric_stats=numeric_stats,
            string_lengths=string_lengths,
            empty_string_count=empty_string_count,
            is_constant=is_constant,
            warnings=tuple(warnings),
        )

    # Compute dataset-level metrics
    row_count = adapter.row_count()
    column_count = len(names)
    # A hidden identifier can distinguish otherwise identical rows.
    duplicate_count = adapter.duplicate_count()

    # Compute quality score
    quality_score = _compute_quality_score(columns, row_count, duplicate_count)

    # Generate suggestions
    suggestions = _suggest_from_profiles(columns, duplicate_count) if include_details else []

    return ProfileReport(
        quality_score=quality_score,
        row_count=row_count,
        column_count=column_count,
        duplicate_count=duplicate_count,
        columns=columns,
        suggestions=suggestions,
    )


def _compute_quality_score(
    columns: dict[str, ColumnProfile],
    row_count: int,
    duplicate_count: int,
) -> float:
    """Compute an overall quality score from 0 to 100.

    Scoring factors:
    - Completeness (null rates across columns) — 40 points
    - Uniqueness (duplicate rows) — 20 points
    - Consistency (constant columns, high cardinality) — 20 points
    - Validity (empty strings, warnings) — 20 points
    """
    if not columns or row_count == 0:
        return 100.0

    # Completeness: average (1 - null_rate) across columns
    avg_completeness = sum(1 - cp.null_rate for cp in columns.values()) / len(columns)
    completeness_score = avg_completeness * 40

    # Uniqueness: penalize duplicate rows
    dup_rate = duplicate_count / row_count if row_count > 0 else 0
    uniqueness_score = (1 - dup_rate) * 20

    # Consistency: penalize constant and all-null columns
    problem_cols = sum(
        1 for cp in columns.values()
        if cp.is_constant or cp.null_rate == 1.0
    )
    consistency_score = max(0, (1 - problem_cols / len(columns)) * 20)

    # Validity: penalize columns with warnings
    warning_cols = sum(1 for cp in columns.values() if cp.warnings)
    validity_score = max(0, (1 - warning_cols / len(columns)) * 20)

    return round(
        completeness_score + uniqueness_score + consistency_score + validity_score,
        1,
    )
