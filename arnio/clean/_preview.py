"""Dry-run Arnio cleaning steps and trace affected rows to the input frame."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import pandas as pd
from pandas.api.types import is_object_dtype, is_scalar

from arnio._guard import Collision, KeyConflict, _duplicates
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


@dataclass(frozen=True, eq=False)
class CleaningPreview:
    """A frozen summary plus private input and result snapshots. Keep it out of logs."""

    steps: tuple[StepPreview, ...]
    key: str | None
    collisions: tuple[Collision, ...]
    _source: pd.DataFrame = field(repr=False)
    _result: pd.DataFrame = field(repr=False)

    @property
    def blocked(self) -> bool:
        """New identifier collisions always prevent applying the plan."""
        return bool(self.collisions)

    @property
    def requires_review(self) -> bool:
        """Loss of rows or columns, type changes and new duplicates need review."""
        return self.blocked or any(
            step.removed_positions or step.removed_columns
            or step.dtype_changes or step.new_duplicates
            for step in self.steps
        )

    @property
    def removed_positions(self) -> tuple[int, ...]:
        """Zero-based input positions removed anywhere in the pipeline."""
        return tuple(sorted(i for step in self.steps for i in step.removed_positions))

    def report(self) -> str:
        """Return aggregate counts. A cell edited twice contributes two edits."""
        keys = str(len(self.collisions)) if self.key is not None else "not checked"
        action = "BLOCKED" if self.blocked else "REVIEW" if self.requires_review else "READY"
        return "\n".join((
            f"Rows analyzed: {len(self._source)}",
            f"Rows remaining: {len(self._result)}",
            f"Cell edits: {sum(s.cell_edits for s in self.steps)}",
            f"New duplicate rows: {sum(len(s.new_duplicates) for s in self.steps)}",
            f"Key collision events: {keys}",
            f"Rows removed: {len(self._source) - len(self._result)}",
            f"Columns removed: {sum(len(s.removed_columns) for s in self.steps)}",
            f"Columns renamed: {sum(len(s.renamed_columns) for s in self.steps)}",
            f"Column type changes: {sum(len(s.dtype_changes) for s in self.steps)}",
            f"Recommendation: {action}",
        ))

    def apply(self, frame: pd.DataFrame, *, confirm: bool = False) -> pd.DataFrame:
        """Return an independent copy of the reviewed result for unchanged input."""
        if self.blocked:
            raise KeyConflict("New key collisions detected. Revise the steps and preview again.")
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


def _check_frame(frame: pd.DataFrame) -> None:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("Expected a pandas DataFrame")
    if not frame.columns.is_unique or not all(isinstance(c, str) for c in frame.columns):
        raise ValueError("Preview requires unique string column names")
    for column, dtype in frame.dtypes.items():
        if not is_object_dtype(dtype) and not isinstance(dtype, pd.CategoricalDtype):
            continue
        if not all(is_scalar(value) for value in frame[column]):
            raise TypeError("Preview requires scalar cells. Expand nested data first.")


def _unchanged(frame: pd.DataFrame, source: pd.DataFrame) -> bool:
    if not (
        isinstance(frame, pd.DataFrame)
        and frame.index.identical(source.index)
        and frame.columns.identical(source.columns)
        and frame.equals(source)
    ):
        return False
    # DataFrame.equals treats True and 1 as equal inside an object column.
    return all(
        type(a) is type(b)
        for col, dtype in source.dtypes.items()
        if is_object_dtype(dtype)
        for a, b in zip(frame[col], source[col], strict=True)
    )


def _identifiers(frame: pd.DataFrame, key: str) -> tuple[str, ...]:
    if key not in frame:
        raise KeyError(key)
    values = tuple(frame[key])
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("The protected key must contain nonblank text throughout the preview")
    return values


def _duplicate_rows(frame: pd.DataFrame) -> list[bool]:
    # pandas returns an empty Series on zero-column frames, regardless of row count.
    return list(frame.duplicated()) if len(frame.columns) else [False] * len(frame)


def _removed_mask(before: pd.DataFrame, name: str, params: dict[str, Any]) -> list[bool]:
    # The two filtering steps reset labels. Derive their masks before resetting
    # the index, without adding a column that would affect row equality.
    if name == "drop_duplicates":
        return _duplicate_rows(before)
    if name == "drop_nulls":
        cols = params.get("columns")
        subset = before if cols is None else before[cols]
        missing = subset.isna()
        if params.get("how", "any") == "all":
            return list(missing.all(axis=1))
        return list(missing.any(axis=1))
    raise ValueError("Expected a row filtering operation")


def _different(a: Any, b: Any) -> bool:
    if pd.isna(a):
        return not bool(pd.isna(b))
    return bool(pd.isna(b)) or bool(a != b)


def _describe(
    before: pd.DataFrame,
    after: pd.DataFrame,
    name: str,
    positions: list[int],
    removed: tuple[int, ...],
) -> StepPreview:
    if name in {"drop_duplicates", "drop_nulls"}:
        return StepPreview(name, 0, (), removed, (), (), (), ())
    # Both frames have already passed the string column name check.
    columns = [c for c in before if isinstance(c, str)]
    dropped = tuple(c for c in columns if name == "drop_columns" and c not in after)
    pairs = list(zip((c for c in columns if c not in dropped), after.columns, strict=True))
    renamed = tuple((a, b) for a, b in pairs if a != b)
    types = tuple(b for a, b in pairs if before[a].dtype != after[b].dtype)
    changes: set[int] = set()
    count = 0
    for a, b in pairs:
        is_object = is_object_dtype(before[a].dtype) and is_object_dtype(after[b].dtype)
        if not is_object and before[a].equals(after[b]):
            continue
        for pos, left, right in zip(positions, before[a], after[b], strict=True):
            if _different(left, right) or (
                is_object and type(left) is not type(right) and not pd.isna(left)
            ):
                count += 1
                changes.add(pos)
    new = tuple(
        pos for pos, old, now in zip(
            positions, _duplicate_rows(before), _duplicate_rows(after), strict=True
        )
        if now and not old
    )
    return StepPreview(name, count, tuple(sorted(changes)), (), new, dropped, renamed, types)


def preview(
    frame: pd.DataFrame, steps: Sequence[StepSpec] | Pipeline, *, key: str | None = None
) -> CleaningPreview:
    """Simulate built-in cleaning steps on a pandas DataFrame without editing it.

    Pass a nonblank text key to detect new identifier collisions. Duplicate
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
    current = source
    positions = list(range(len(source)))
    results: list[StepPreview] = []
    collisions: list[Collision] = []
    original_key = key
    if key is not None and (not isinstance(key, str) or not key):
        raise ValueError("Pass one protected text column name")
    if key is not None:
        _identifiers(source, key)
    for index, (name, params) in enumerate(operations):
        try:
            after: pd.DataFrame = clean(current, [(name, params)])
        except PipelineError as error:
            cause = error.__cause__ if isinstance(error.__cause__, Exception) else error
            raise PipelineError(name, index, cause) from cause
        _check_frame(after)
        removed: tuple[int, ...] = ()
        kept = positions
        if name in {"drop_nulls", "drop_duplicates"}:
            mask = _removed_mask(current, name, params)
            removed = tuple(i for i, drop in zip(positions, mask, strict=True) if drop)
            kept = [i for i, drop in zip(positions, mask, strict=True) if not drop]
        if len(kept) != len(after):
            raise ValueError("Could not trace row positions for this step")
        step = _describe(current, after, name, positions, removed)
        if key is not None:
            if key in step.removed_columns:
                raise ValueError("Cannot remove the protected key")
            previous = _identifiers(current, key)
            key = dict(step.renamed_columns).get(key, key)
            updated = _identifiers(after, key)
            if not removed and previous != updated:
                for group in _duplicates(updated):
                    if any(previous[i] != previous[group[0]] for i in group):
                        rows = tuple(positions[i] for i in group)
                        collisions.append(Collision(index + 1, name, rows))
        results.append(step)
        positions = kept
        current = after
    return CleaningPreview(tuple(results), original_key, tuple(collisions), source, current)
