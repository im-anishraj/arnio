"""Preview text identifier changes without editing the input DataFrame."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pandas as pd

from arnio.exceptions import ArnioError

if TYPE_CHECKING:
    from collections.abc import Callable


class KeyConflict(ArnioError, ValueError):
    """Applying a plan would collapse previously distinct identifiers."""


@dataclass(frozen=True)
class Collision:
    """A group that first joined at this step. Positions are zero-based."""

    step: int
    operation: str
    positions: tuple[int, ...]


def _unpad(value: str) -> str:
    if not value.isascii() or not value.isdecimal():
        raise ValueError("unpad_digits requires ASCII digits only")
    return value.lstrip("0") or "0"


_EDITS: dict[str, Callable[[str], str]] = {
    "strip": str.strip,
    "lower": str.lower,
    "casefold": str.casefold,
    "unpad_digits": _unpad,
}


def _checked_column(frame: pd.DataFrame, key: str) -> pd.Series:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("Expected a pandas DataFrame")
    if not isinstance(key, str) or not key:
        raise ValueError("Give a single text column name")
    if not frame.columns.is_unique or isinstance(frame.columns, pd.MultiIndex):
        raise ValueError("Expected unique, flat column names")
    if key not in frame.columns:
        raise KeyError(key)
    series = frame[key]
    if isinstance(series.dtype, pd.CategoricalDtype):
        raise TypeError("Convert categorical identifiers to string explicitly")
    return series


def _duplicates(values: tuple[str, ...]) -> tuple[tuple[int, ...], ...]:
    # Most identifiers are unique. Only allocate a list on the second sighting.
    # Dict iteration orders conflicts by the first row in each group.
    groups: dict[str, int | list[int]] = {}
    for pos, value in enumerate(values):
        previous = groups.get(value)
        if previous is None:
            groups[value] = pos
        elif isinstance(previous, int):
            groups[value] = [previous, pos]
        else:
            previous.append(pos)
    return tuple(tuple(g) for g in groups.values() if isinstance(g, list))


def _scan(
    original: tuple[str, ...], steps: tuple[str, ...]
) -> tuple[tuple[str, ...], tuple[tuple[int, ...], ...], tuple[Collision, ...]]:
    # Equal inputs to a deterministic edit stay equal. A new collision occurs
    # exactly when one output has more than one distinct immediate predecessor.
    for pos, value in enumerate(original):
        if not isinstance(value, str):
            raise TypeError(f"Expected a non-null text identifier at position {pos}")
        if not value.strip():
            raise ValueError(f"Blank identifier at position {pos}")
    existing = _duplicates(original)

    current = original
    collisions: list[Collision] = []
    for number, operation in enumerate(steps, 1):
        edit = _EDITS[operation]
        after = tuple(edit(value) for value in current)
        for group in _duplicates(after):
            first = current[group[0]]
            if any(current[i] != first for i in group):
                collisions.append(Collision(number, operation, group))
        current = after
    return current, existing, tuple(collisions)


@dataclass(frozen=True, eq=False)
class KeyPreview:
    """Changes for one key. No raw identifiers in the default representation."""

    key: str
    steps: tuple[str, ...]
    changed: int
    existing_duplicates: tuple[tuple[int, ...], ...]
    collisions: tuple[Collision, ...]
    _source: pd.Series = field(repr=False)
    _result: tuple[str, ...] = field(repr=False)

    @property
    def blocked(self) -> bool:
        return bool(self.collisions)

    def summary(self) -> dict[str, int | bool]:
        """Counts only. Collision events may share positions across steps."""
        return {
            "rows": len(self._result),
            "changed": self.changed,
            "existing_duplicate_groups": len(self.existing_duplicates),
            "collision_events": len(self.collisions),
            "blocked": self.blocked,
        }

    def apply(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Return a copy after checking the original key and index again."""
        if self.blocked:
            event = self.collisions[0]
            raise KeyConflict(
                f"Step {event.step} ({event.operation}) combines distinct IDs "
                f"at positions {event.positions[:8]}. Review the original rows."
            )
        actual = _checked_column(frame, self.key)
        if not actual.index.identical(self._source.index) or not actual.equals(self._source):
            raise ValueError("Key or index changed since preview. Preview again.")
        out: pd.DataFrame = frame.copy(deep=True)
        if self.changed:
            # Keep a typed Series. A bare array can be re-inferred as str
            # on pandas 3, and whole-column loc assignment differs on 1.5.
            updated = actual.copy(deep=True)
            updated.iloc[:] = list(self._result)
            out[self.key] = updated
            if out[self.key].dtype != actual.dtype or tuple(out[self.key]) != self._result:
                raise ValueError("Column dtype cannot represent the previewed identifiers")
        return out


def preview_keys(
    frame: pd.DataFrame, *, key: str, steps: Sequence[str]
) -> KeyPreview:
    """Preview strip, lower, casefold or unpad_digits. No rows are removed.

    Existing duplicates are reported separately. Only new collisions block
    application. The returned object retains a private copy of the key in memory.
    """
    if isinstance(steps, (str, bytes)) or not isinstance(steps, Sequence):
        raise TypeError("Pass steps as a sequence such as ['strip', 'lower']")
    operations = tuple(steps)
    for op in operations:
        if not isinstance(op, str) or op not in _EDITS:
            raise ValueError("Use strip, lower, casefold or unpad_digits")
    source = _checked_column(frame, key).copy(deep=True)
    source.index = source.index.copy(deep=True)
    original = tuple(source)
    result, existing, conflicts = _scan(original, operations)
    changed = sum(a != b for a, b in zip(original, result, strict=True))
    return KeyPreview(key, operations, changed, existing, conflicts, source, result)
