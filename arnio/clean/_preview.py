"""Dry-run Arnio cleaning steps and trace affected rows to the input frame."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from pandas.api.types import is_object_dtype, is_scalar

from arnio._guard import Collision, KeyConflict, _duplicates
from arnio._protection import Protection, ProtectionError, Violation, _Checks
from arnio.adapt._pandas import _row_duplicates
from arnio.clean._pipeline import Pipeline, _normalize_step, clean
from arnio.clean._registry import _BUILTIN_STEPS
from arnio.exceptions import PipelineError

if TYPE_CHECKING:
    from arnio.clean._pipeline import StepSpec


@dataclass(frozen=True)
class StepPreview:
    """One cleaning operation. All row positions refer to the original frame."""

    operation: str
    cell_edits: int
    changed_positions: tuple[int, ...]
    removed_positions: tuple[int, ...]
    new_duplicates: tuple[int, ...]
    removed_columns: tuple[str, ...]
    renamed_columns: tuple[tuple[str, str], ...]
    dtype_changes: tuple[str, ...]
    index_reset: bool = False
    new_missing_positions: tuple[int, ...] = ()


@dataclass(frozen=True, eq=False)
class CleaningPreview:
    """A frozen summary plus private input and result snapshots. Keep it out of logs."""

    steps: tuple[StepPreview, ...]
    key: str | None
    collisions: tuple[Collision, ...]
    _source: pd.DataFrame = field(repr=False)
    _result: pd.DataFrame = field(repr=False)
    violations: tuple[Violation, ...] = ()

    @property
    def blocked(self) -> bool:
        """New identifier collisions and protection violations prevent application."""
        return bool(self.collisions or self.violations)

    @property
    def requires_review(self) -> bool:
        """Loss of rows or columns, type changes and new duplicates need review."""
        return self.blocked or any(
            step.removed_positions or step.removed_columns
            or step.dtype_changes or step.new_duplicates
            or step.index_reset or step.new_missing_positions
            for step in self.steps
        )

    @property
    def removed_positions(self) -> tuple[int, ...]:
        """Zero-based input positions removed anywhere in the pipeline."""
        return tuple(sorted(i for step in self.steps for i in step.removed_positions))

    def summary(self) -> dict[str, int | str | None]:
        """JSON-compatible counts with no column names, input values or row labels."""
        return {
            "rows_in": len(self._source),
            "rows_out": len(self._result),
            "cell_edits": sum(s.cell_edits for s in self.steps),
            "new_duplicate_rows": sum(len(s.new_duplicates) for s in self.steps),
            "collision_events": len(self.collisions) if self.key is not None else None,
            "rows_removed": len(self._source) - len(self._result),
            "columns_removed": sum(len(s.removed_columns) for s in self.steps),
            "columns_renamed": sum(len(s.renamed_columns) for s in self.steps),
            "dtype_changes": sum(len(s.dtype_changes) for s in self.steps),
            "index_resets": sum(s.index_reset for s in self.steps),
            "rows_with_new_nulls": len({i for s in self.steps for i in s.new_missing_positions}),
            **({"violations": len(self.violations)} if self.violations else {}),
            "recommendation": "BLOCKED" if self.blocked else "REVIEW" if self.requires_review else "READY",
        }

    def report(self) -> str:
        """Return aggregate counts. A cell edited twice contributes two edits."""
        counts = self.summary()
        labels = (
            ("Rows analyzed", "rows_in"),
            ("Rows remaining", "rows_out"),
            ("Cell edits", "cell_edits"),
            ("New duplicate rows", "new_duplicate_rows"),
            ("Key collision events", "collision_events"),
            ("Rows removed", "rows_removed"),
            ("Columns removed", "columns_removed"),
            ("Columns renamed", "columns_renamed"),
            ("Column type changes", "dtype_changes"),
            ("Index resets", "index_resets"),
            ("Rows with new nulls", "rows_with_new_nulls"),
            ("Recommendation", "recommendation"),
        )
        lines = [
            f"{label}: {counts[key] if counts[key] is not None else 'not checked'}"
            for label, key in labels
        ]
        for breach in self.violations:
            lines.append(f"Step {breach.step} ({breach.operation}) · {breach.rule} · {breach.reason}")
        return "\n".join(lines)

    def apply(self, frame: pd.DataFrame, *, confirm: bool = False) -> pd.DataFrame:
        """Return an independent copy of the reviewed result for unchanged input."""
        if self.collisions:
            raise KeyConflict("New key collisions detected. Revise the steps and preview again.")
        if self.violations:
            failure = self.violations[0]
            raise ProtectionError(f"Step {failure.step} violates {failure.rule}. Preview a revised plan.")
        if self.requires_review and confirm is not True:
            raise ValueError("Review the affected rows and columns before using confirm=True")
        if not _unchanged(frame, self._source):
            raise ValueError("Input changed since preview. Preview again.")
        return _snapshot(self._result)


def _snapshot(frame: pd.DataFrame) -> pd.DataFrame:
    out: pd.DataFrame = frame.copy(deep=True)
    out.index = frame.index.copy(deep=True)
    out.columns = frame.columns.copy(deep=True)
    return out


def _check_frame(frame: pd.DataFrame) -> bool:
    """Validate scalar cells and identify tables of one native integer dtype."""
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("Expected a pandas DataFrame")
    if not frame.columns.is_unique or not all(isinstance(c, str) for c in frame.columns):
        raise ValueError("Preview requires unique string column names")
    dtypes = frame.dtypes
    first = next(iter(dtypes), None)
    if (
        isinstance(first, np.dtype)
        and first.kind in "iu"
        and all(dtype == first for dtype in dtypes)
    ):
        return True
    for column, dtype in dtypes.items():
        if not is_object_dtype(dtype) and not isinstance(dtype, pd.CategoricalDtype):
            continue
        if not all(is_scalar(value) for value in frame[column]):
            raise TypeError("Preview requires scalar cells. Expand nested data first.")
    return False


def _same_representation(a: Any, b: Any) -> bool:
    """Check distinctions that scalar equality can ignore in object columns."""
    if type(a) is not type(b):
        return False
    # Equal instants can have different local dates. Repeated wall times at
    # the end of daylight saving can also compare equal across two folds.
    if isinstance(a, (datetime, time)) and a is not pd.NaT:
        return (a.tzinfo, a.fold, a.tzname()) == (b.tzinfo, b.fold, b.tzname())
    return True


def _same_index(left: pd.Index, right: pd.Index) -> bool:
    if not left.identical(right):
        return False
    if isinstance(left, pd.CategoricalIndex) and isinstance(right, pd.CategoricalIndex):
        return _same_index(left.categories, right.categories)
    if isinstance(left, pd.MultiIndex) and isinstance(right, pd.MultiIndex):
        return all(_same_index(a, b) for a, b in zip(left.levels, right.levels, strict=True))
    return not is_object_dtype(left.dtype) or all(
        _same_representation(a, b) for a, b in zip(left, right, strict=True)
    )


def _unchanged(
    frame: pd.DataFrame, source: pd.DataFrame, *, integers: bool = False
) -> bool:
    if not (
        isinstance(frame, pd.DataFrame)
        and _same_index(frame.index, source.index)
        and frame.columns.identical(source.columns)
        and frame.equals(source)
    ):
        return False
    if integers:
        return True  # Frame equality already checked the dtype and each integer.
    # Pandas ignores the order of unordered categories in equality, even
    # though it affects category codes and the result of sorting.
    for col, dtype in source.dtypes.items():
        if isinstance(dtype, pd.CategoricalDtype):
            if not _same_index(dtype.categories, frame[col].cat.categories):
                return False
        elif is_object_dtype(dtype) and any(
            not _same_representation(a, b)
            for a, b in zip(frame[col], source[col], strict=True)
        ):
            return False
    return True


def _identifiers(frame: pd.DataFrame, key: str) -> tuple[str, ...]:
    if key not in frame:
        raise KeyError(key)
    values = tuple(frame[key].tolist())
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("The protected key must contain nonblank text throughout the preview")
    return values


def _duplicate_rows(frame: pd.DataFrame) -> pd.Series:
    # Masks use a RangeIndex throughout. Duplicate input labels must never align rows.
    if not len(frame.columns):
        empty: pd.Series = pd.Series(False, index=pd.RangeIndex(len(frame)), dtype=bool)
        return empty
    return _row_duplicates(frame).reset_index(drop=True)


def _filter_mask(
    before: pd.DataFrame, name: str, params: dict[str, Any], duplicates: pd.Series | None
) -> pd.Series:
    if name == "drop_duplicates":
        return _duplicate_rows(before) if duplicates is None else duplicates
    cols = params.get("columns")
    if isinstance(cols, str):
        cols = [cols]
    subset = before if cols is None else before[cols]
    missing = subset.isna()
    mask: pd.Series = missing.all(axis=1) if params.get("how") == "all" else missing.any(axis=1)
    return mask.reset_index(drop=True)


def _positions(positions: pd.Index, mask: pd.Series) -> tuple[int, ...]:
    return tuple(positions[mask.to_numpy(dtype=bool)].tolist())


def _edit_mask(left: pd.Series, right: pd.Series) -> pd.Series:
    # Use pandas kernels for homogeneous columns. Mixed object columns require
    # scalar type checks so a transition between True and 1 remains visible.
    if left.dtype == right.dtype and not is_object_dtype(left.dtype):
        # NaN != NaN under pandas' default string dtype. Two existing
        # missing values must not be reported as a new edit.
        old_null, new_null = left.isna(), right.isna()
        delta = (left.ne(right).fillna(False) & ~(old_null | new_null)) | (old_null ^ new_null)
        return delta.astype(bool).reset_index(drop=True)

    mixed = is_object_dtype(left.dtype) and is_object_dtype(right.dtype)

    def different(a: Any, b: Any) -> bool:
        if pd.isna(a):
            return not bool(pd.isna(b))
        if pd.isna(b):
            return True
        if mixed and not _same_representation(a, b):
            return True
        return bool(a != b)

    return pd.Series(
        [different(a, b) for a, b in zip(left, right, strict=True)], dtype=bool
    )


def _describe(
    before: pd.DataFrame,
    after: pd.DataFrame,
    name: str,
    positions: pd.Index,
    new_duplicates: tuple[int, ...],
) -> StepPreview:
    columns = [c for c in before if isinstance(c, str)]
    dropped = tuple(c for c in columns if name == "drop_columns" and c not in after)
    pairs = list(zip((c for c in columns if c not in dropped), after.columns, strict=True))
    renamed = tuple((a, b) for a, b in pairs if a != b)
    types = tuple(b for a, b in pairs if before[a].dtype != after[b].dtype)
    changes = pd.Series(False, index=pd.RangeIndex(len(before)), dtype=bool)
    new_missing = changes.copy()
    count = 0
    for a, b in pairs:
        left, right = before[a], after[b]
        if not is_object_dtype(left.dtype) and left.equals(right):
            continue
        mask = _edit_mask(left, right)
        count += int(mask.sum())
        changes |= mask
        new_missing |= (left.notna() & right.isna()).reset_index(drop=True)
    return StepPreview(
        name, count, _positions(positions, changes), (), new_duplicates, dropped,
        renamed, types, new_missing_positions=_positions(positions, new_missing),
    )


def _key_conflicts(
    frame: pd.DataFrame, key: str, previous: tuple[str, ...], updated: tuple[str, ...],
    positions: pd.Index, number: int, operation: str,
) -> list[Collision]:
    # Most identifiers are unique. Only group repeated values in Python.
    repeated = frame[key].duplicated(keep=False).to_numpy().nonzero()[0].tolist()
    conflicts = []
    for group in _duplicates(tuple(updated[i] for i in repeated)):
        first = previous[repeated[group[0]]]
        if any(previous[repeated[i]] != first for i in group):
            rows = tuple(int(positions[repeated[i]]) for i in group)
            conflicts.append(Collision(number, operation, rows))
    return conflicts


def preview(
    frame: pd.DataFrame, steps: Sequence[StepSpec] | Pipeline, *, key: str | None = None,
    protect: Sequence[Protection] = (),
) -> CleaningPreview:
    """Simulate built-in cleaning steps on a pandas DataFrame without editing it.

    Pass a nonblank text key to detect new identifier collisions. Duplicate
    values, lost totals, missing cells and row loss can be checked with protect.
    Each rule records its first failure, including across renames. Duplicate
    rows use pandas' keep-first semantics. A preview retains full input and
    result snapshots, so preview a representative sample first for large jobs.
    """
    _check_frame(frame)
    if isinstance(steps, Pipeline):
        specs: Sequence[StepSpec] = steps.steps
    elif isinstance(steps, (str, bytes)) or not isinstance(steps, Sequence):
        raise TypeError("Pass a sequence of cleaning steps or a Pipeline")
    else:
        specs = steps
    operations = [_normalize_step(spec) for spec in specs]
    if any(name not in _BUILTIN_STEPS for name, _ in operations):
        raise ValueError("Only built-in cleaning steps can be previewed")
    source = _snapshot(frame)
    checks = _Checks(source, protect)
    current = source
    positions: pd.Index = pd.RangeIndex(len(source))
    duplicates: pd.Series | None = None
    results: list[StepPreview] = []
    collisions: list[Collision] = []
    original_key = key
    if key is not None and (not isinstance(key, str) or not key):
        raise ValueError("Pass one protected text column name")
    previous = _identifiers(source, key) if key is not None else ()
    for index, (name, params) in enumerate(operations):
        try:
            after: pd.DataFrame = clean(current, [(name, params)])
        except PipelineError as error:
            cause = error.__cause__ if isinstance(error.__cause__, Exception) else error
            raise PipelineError(name, index, cause) from cause
        _check_frame(after)
        if name in {"drop_nulls", "drop_duplicates"}:
            mask = _filter_mask(current, name, params, duplicates)
            removed = _positions(positions, mask)
            keep = ~mask.to_numpy(dtype=bool)
            retained_index = current.index[keep] if removed else current.index
            if removed:
                positions = positions[keep]
            if len(positions) != len(after):
                raise ValueError("Could not trace row positions for this step")
            step = StepPreview(
                name, 0, (), removed, (), (), (), (),
                index_reset=not retained_index.identical(after.index),
            )
            # Filtering can promote a later duplicate to first occurrence.
            duplicates = None
            if key is not None and removed:
                previous = _identifiers(after, key)
        else:
            if duplicates is None:
                duplicates = _duplicate_rows(current)
            updated_mask = _duplicate_rows(after)
            newly_duplicated = _positions(positions, updated_mask & ~duplicates)
            duplicates = updated_mask
            step = _describe(current, after, name, positions, newly_duplicated)
            if key is not None:
                if key in step.removed_columns:
                    raise ValueError("Cannot remove the protected key")
                key = dict(step.renamed_columns).get(key, key)
                updated = _identifiers(after, key)
                if previous != updated:
                    collisions.extend(
                        _key_conflicts(after, key, previous, updated, positions, index + 1, name)
                    )
                previous = updated
        checks.check(index + 1, name, current, after, step.renamed_columns)
        results.append(step)
        current = after
    return CleaningPreview(
        tuple(results), original_key, tuple(collisions), source, current,
        tuple(checks.failures.values()),
    )
