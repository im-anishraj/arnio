"""Predict a pandas equality join without allocating its output rows."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

import pandas as pd

from arnio._guard import _EDITS
from arnio._matching import Key, _groups, _paired_keys
from arnio._protection import ProtectionError, _total
from arnio.clean._preview import _snapshot, _unchanged

if TYPE_CHECKING:
    from decimal import Decimal


@dataclass(frozen=True)
class MatchChange:
    """A left row gained, lost or switched matches at a particular edit."""

    step: int
    operation: str
    left_position: int
    before: tuple[int, ...]
    after: tuple[int, ...]

    @property
    def kind(self) -> str:
        return (
            "gained" if not self.before else "lost" if not self.after else "reassigned"
        )


@dataclass(frozen=True)
class MergeTotal:
    """Weighted left-column totals and the amount on reassigned source rows."""

    before: Decimal
    after: Decimal
    reassigned: Decimal


@dataclass(frozen=True, eq=False)
class MergePreview:
    """An auditable join plan. Positions refer to the two original DataFrames."""

    on: str
    how: Literal["left", "inner", "right", "outer"]
    expected_rows: int
    unmatched_left: tuple[int, ...] = field(repr=False)
    unmatched_right: tuple[int, ...] = field(repr=False)
    null_matches: int
    many_to_many_keys: int
    expanded_rows: int
    changes: tuple[MatchChange, ...] = field(repr=False)
    blocked_reasons: tuple[str, ...]
    _totals: tuple[tuple[str, MergeTotal], ...] = field(repr=False)
    _left: pd.DataFrame = field(repr=False)
    _right: pd.DataFrame = field(repr=False)
    _edited: pd.Series | None = field(repr=False)

    @property
    def totals(self) -> dict[str, MergeTotal]:
        return dict(self._totals)

    @property
    def reassignments(self) -> tuple[MatchChange, ...]:
        return tuple(c for c in self.changes if c.kind == "reassigned")

    @property
    def blocked(self) -> bool:
        return bool(self.blocked_reasons)

    @property
    def requires_review(self) -> bool:
        return bool(
            self.blocked
            or self.changes
            or self.unmatched_left
            or self.unmatched_right
            or self.expanded_rows
            or self._edited is not None
        )

    def summary(self) -> dict[str, Any]:
        """Aggregate diagnostics only. Access totals and changes separately."""
        return {
            "left_rows": len(self._left),
            "right_rows": len(self._right),
            "expected_rows": self.expected_rows,
            "expanded_rows": self.expanded_rows,
            "unmatched_left": len(self.unmatched_left),
            "unmatched_right": len(self.unmatched_right),
            "null_matches": self.null_matches,
            "many_to_many_keys": self.many_to_many_keys,
            "match_changes": len(self.changes),
            "reassignments": len(self.reassignments),
            "blocked_reasons": list(self.blocked_reasons),
            "recommendation": "BLOCKED"
            if self.blocked
            else "REVIEW"
            if self.requires_review
            else "READY",
        }

    def to_json(self) -> str:
        return json.dumps(self.summary(), indent=2)

    def report(self) -> str:
        """Include amounts for explicitly protected columns, never raw keys."""
        counts = self.summary()
        lines = [
            f"Left rows: {len(self._left):,}   Right rows: {len(self._right):,}",
            f"Expected rows: {self.expected_rows:,}   Extra matches: {self.expanded_rows:,}",
            f"Unmatched left: {len(self.unmatched_left):,}   Unmatched right: {len(self.unmatched_right):,}",
            f"Null matches: {self.null_matches:,}   Many-to-many keys: {self.many_to_many_keys:,}",
            f"Changed matches: {len(self.changes):,}   Reassignments: {counts['reassignments']:,}",
        ]
        if self.changes:
            first = self.changes[0]
            lines.append(
                f"First change: step {first.step} ({first.operation}), left position {first.left_position}"
            )
        for column, total in self._totals:
            lines.append(
                f"{column!r}: {total.before} -> {total.after}   Reassigned: {total.reassigned}"
            )
        lines.extend(self.blocked_reasons)
        lines.append(f"Recommendation: {counts['recommendation']}")
        return "\n".join(lines)

    def apply(
        self,
        left: pd.DataFrame,
        right: pd.DataFrame,
        *,
        confirm: bool = False,
    ) -> pd.DataFrame:
        """Materialize the reviewed join once, after checking both inputs."""
        if self.blocked:
            raise ProtectionError("Merge blocked. " + " ".join(self.blocked_reasons))
        if self.requires_review and confirm is not True:
            raise ValueError("Review the merge before using confirm=True")
        if not _unchanged(left, self._left) or not _unchanged(right, self._right):
            raise ValueError("Input changed since preview. Preview again.")
        prepared = _snapshot(self._left)
        if self._edited is not None:
            prepared[self.on] = self._edited
        result: pd.DataFrame = prepared.merge(self._right, on=self.on, how=self.how)
        if len(result) != self.expected_rows:
            raise ProtectionError("Actual row count differs from the preview")
        for column, total in self._totals:
            if _total(result[column]) != total.after:
                raise ProtectionError("A protected total changed during merge")
        return result


_RELATIONSHIPS = {
    "one_to_one": "1:1",
    "one_to_many": "1:m",
    "many_to_one": "m:1",
    "many_to_many": "m:m",
    "1:1": "1:1",
    "1:m": "1:m",
    "m:1": "m:1",
    "m:m": "m:m",
}


def _edit_keys(
    series: pd.Series,
    keys: list[Key],
    right: dict[Key, tuple[int, ...]],
    steps: Sequence[str],
) -> tuple[list[Key], pd.Series | None, tuple[MatchChange, ...], bool]:
    changes: list[MatchChange] = []
    current = keys
    collision = False
    for number, op in enumerate(steps, 1):
        if not isinstance(op, str) or op not in _EDITS:
            raise ValueError(
                "Use strip, lower, casefold or unpad_digits for merge keys"
            )
        updated: list[Key] = []
        for pos, value in enumerate(current):
            if value is None:
                updated.append(None)
                continue
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Key edits require nonblank text or missing values")
            new = _EDITS[op](value)
            updated.append(new)
            if value != new:
                old_rows, new_rows = right.get(value, ()), right.get(new, ())
                if old_rows or new_rows:
                    changes.append(MatchChange(number, op, pos, old_rows, new_rows))
        collision |= len(set(updated)) < len(set(current))
        current = updated
    edited = None
    if current != keys:
        if isinstance(series.dtype, pd.CategoricalDtype):
            raise ValueError("Convert categorical keys to strings before editing")
        edited = series.copy(deep=True)
        edited.iloc[:] = [
            v if v is not None else raw for v, raw in zip(current, series, strict=True)
        ]
        if edited.dtype != series.dtype:
            raise ValueError("The key dtype cannot represent this edit")
    return current, edited, tuple(changes), collision


def preview_merge(
    left: pd.DataFrame,
    right: pd.DataFrame,
    *,
    on: str,
    how: Literal["left", "inner", "right", "outer"] = "left",
    steps: Sequence[str] = (),
    protect: Sequence[str] = (),
    validate: str | None = None,
    max_rows: int | None = None,
) -> MergePreview:
    """Forecast a single-column pandas join, editing the left key only.

    Protect left numeric columns by name. Null matches, many-to-many matches,
    reassignments, lost matches, key collisions and policy violations block
    application. Review new matches and unmatched rows before confirming.
    """
    if how not in ("inner", "outer", "left", "right"):
        raise ValueError("Use left, inner, right or outer")
    if validate is not None and validate not in _RELATIONSHIPS:
        raise ValueError("Use a pandas merge relationship such as m:1")
    if max_rows is not None and (type(max_rows) is not int or max_rows < 0):
        raise ValueError("max_rows must be a nonnegative integer")
    for options in (steps, protect):
        if isinstance(options, (str, bytes)) or not isinstance(options, Sequence):
            raise TypeError("Pass steps and protect as sequences of names")
    a, b = _paired_keys(left, right, on)
    overlap = (set(left.columns) & set(right.columns)) - {on}
    names = [c + "_x" if c in overlap else c for c in left.columns]
    names += [c + "_y" if c in overlap else c for c in right.columns if c != on]
    if len(set(names)) != len(names):
        raise ValueError(
            "Merge suffixes would create duplicate columns. Rename the overlapping columns."
        )
    if on in left.index.names or on in right.index.names:
        raise ValueError("The merge key must not also be an index name")
    # pandas versions disagree on how to combine, for example, int64 and
    # nullable UInt64. Even an apparently successful join can coerce large
    # integers to floats. Do not guess a common representation for callers.
    same_dtype = left[on].dtype == right[on].dtype
    text_keys = (
        left[on].dtype.kind in "OUS"
        and right[on].dtype.kind in "OUS"
        and all(v is None or isinstance(v, str) for values in (a, b) for v in values)
    )
    groups = _groups(b)
    keys, edited, changes, collision = _edit_keys(left[on], a, groups, steps)
    counts = Counter(keys)
    unmatched_left = tuple(i for i, k in enumerate(keys) if k not in groups)
    unmatched_right = tuple(i for i, k in enumerate(b) if k not in counts)
    keep_left = how in ("left", "outer")
    weights = [len(groups[k]) if k in groups else int(keep_left) for k in keys]
    expected = sum(weights) + (len(unmatched_right) if how in ("right", "outer") else 0)
    expanded = sum(max(w - 1, 0) for w in weights)
    nulls = counts[None] * len(groups.get(None, ()))
    many = sum(n > 1 and len(groups.get(k, ())) > 1 for k, n in counts.items())
    reasons = []
    if not same_dtype and not text_keys:
        reasons.append("Convert both merge keys to the same dtype before joining.")
    if (
        how in ("outer", "right")
        and unmatched_right
        and left[on].dtype.kind == "O"
        and any(isinstance(v, int) and abs(v) >= 2**53 for v in a)
    ):
        reasons.append(
            "Convert large object IDs to nullable integers or text to avoid rounding."
        )
    if nulls:
        reasons.append("Missing keys match each other.")
    if many:
        reasons.append("Many-to-many matches would multiply rows.")
    if collision:
        reasons.append("Key edits combine distinct left identifiers.")
    reassigned = {c.left_position for c in changes if c.kind == "reassigned"}
    if reassigned:
        reasons.append("A left row would switch to a different right match.")
    if any(c.kind == "lost" for c in changes):
        reasons.append("A key edit would remove an existing match.")
    if max_rows is not None and expected > max_rows:
        reasons.append("Expected output exceeds max_rows.")
    if validate:
        relation = _RELATIONSHIPS[validate]
        if relation.startswith("1") and len(counts) != len(keys):
            reasons.append("Left keys must be unique.")
        if relation.endswith("1") and len(groups) != len(b):
            reasons.append("Right keys must be unique.")
    totals: dict[str, MergeTotal] = {}
    for name in protect:
        if not isinstance(name, str) or name not in left:
            raise KeyError(name)
        if name == on or name in overlap:
            raise ValueError("Protect a non-key column unique to the left table")
        column = left[name]
        total = MergeTotal(
            _total(column),
            _total(column, weights),
            _total(column.iloc[sorted(reassigned)]),
        )
        totals[name] = total
    if any(total.before != total.after for total in totals.values()):
        reasons.append("A protected total would change.")
    return MergePreview(
        on,
        how,
        expected,
        unmatched_left,
        unmatched_right,
        nulls,
        many,
        expanded,
        changes,
        tuple(reasons),
        tuple(totals.items()),
        _snapshot(left),
        _snapshot(right),
        edited,
    )
