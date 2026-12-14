"""Predict a pandas equality join without allocating its output rows."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

import numpy as np
import pandas as pd

from arnio._guard import _EDITS
from arnio._matching import Key, _groups, _key_column, _paired_keys
from arnio._protection import ProtectionError, _total
from arnio.clean._preview import _snapshot, _unchanged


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
    _integers: bool = field(default=False, repr=False)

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
        if not _unchanged(left, self._left, integers=self._integers) or not _unchanged(
            right, self._right, integers=self._integers
        ):
            raise ValueError("Input changed since preview. Preview again.")
        result = self._lookup()
        if result is None:
            prepared = self._left
            if self._edited is not None:
                prepared = _snapshot(prepared)
                prepared[self.on] = self._edited
            result = prepared.merge(self._right, on=self.on, how=self.how)
        if len(result) != self.expected_rows:
            raise ProtectionError("Actual row count differs from the preview")
        for column, total in self._totals:
            if _total(result[column]) != total.after:
                raise ProtectionError("A protected total changed during merge")
        return result

    def _lookup(self) -> pd.DataFrame | None:
        """Gather a fully matched integer lookup in verified left-row order."""
        left, right = self._left, self._right
        if (
            self.how != "left"
            or self._edited is not None
            or self.unmatched_left
            or self.expanded_rows
            or left.empty
            or type(left) is not pd.DataFrame
            or type(right) is not pd.DataFrame
            or not left.flags.allows_duplicate_labels
            or not right.flags.allows_duplicate_labels
            or left.attrs
            or right.attrs
            or type(left.columns) is not pd.Index
            or type(right.columns) is not pd.Index
            or left.columns.dtype != right.columns.dtype
            or str(left.columns.dtype) not in ("object", "str")
            or left.columns.name is not None
            or right.columns.name is not None
            or len(set(left.columns).intersection(right.columns)) != 1
        ):
            return None
        if self._integers:
            a = left.to_numpy(copy=False).T
            b = right.to_numpy(copy=False).T
            keys = a[left.columns.get_loc(self.on)]
            ids = b[right.columns.get_loc(self.on)]
        else:
            key = left[self.on]
            if not isinstance(key.dtype, np.dtype) or key.dtype.kind not in "iu":
                return None
            ids = right[self.on].to_numpy()
            keys = key.to_numpy()
        # A duplicate that matched would have expanded a left row.
        if self.unmatched_right and not pd.Index(ids).is_unique:
            return None
        # The preview proved full coverage. Invert compact IDs once, then
        # gather by position even if the lookup table is in arbitrary order.
        high = int(ids.max())
        offsets = None
        positions = None
        if high <= min(4 * len(ids), 1_000_000) and ids.min() >= 0:
            offsets = np.full(high + 1, -1, dtype=np.intp)
            offsets[ids] = np.arange(len(ids))
            if self._integers:
                # Both inputs are losslessly represented by their native
                # matrices. Copy the left block once and gather each payload.
                out = dict(zip(left.columns, a.copy(order="K"), strict=True))
                for label, values in zip(right.columns, b, strict=True):
                    if label != self.on:
                        out[label] = values[offsets][keys]
                gathered: pd.DataFrame = pd.DataFrame(out, copy=False)
                return gathered
        result: pd.DataFrame = left.copy(deep=True)
        result.index = pd.RangeIndex(len(left))
        for name in right:
            if name == self.on:
                continue
            column = right[name]
            if offsets is not None and isinstance(column.dtype, np.dtype):
                # Index the small payload directly. Gaps in the lookup
                # cannot be referenced by a fully matched left key.
                payload = column.to_numpy()[offsets]
                data = payload[keys]
            else:
                if positions is None:
                    positions = (
                        offsets[keys]
                        if offsets is not None
                        else pd.Index(ids).get_indexer(pd.Index(keys))
                    )
                    if (positions < 0).any():
                        return None
                data = column.array.take(positions)
            result[name] = pd.Series(data, dtype=column.dtype, copy=False)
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


@dataclass
class _Counts:
    unmatched_left: tuple[int, ...]
    unmatched_right: tuple[int, ...]
    left_unique: bool
    right_unique: bool
    matches: int
    nulls: int
    many: int
    # None means every left row contributes exactly once to protected totals.
    weights: list[int] | np.ndarray | None


def _count_typed(
    left: pd.Series, right: pd.Series, keep_left: bool, protected: bool
) -> _Counts:
    """Count unedited, same-dtype identifiers without boxing individual rows."""
    dtype = left.dtype
    size = len(left) + len(right)
    if isinstance(dtype, np.dtype) and dtype.kind in "iu":
        # bincount copies read-only Series views on some NumPy versions.
        # Read the backing arrays directly. Neither input is modified.
        a, b = np.asarray(left.array), np.asarray(right.array)
        # A bounded, nonnegative domain (e.g. store IDs) needs no hash table.
        # Never allocate an array indexed by an arbitrary large identifier.
        high = max(int(a.max(initial=0)), int(b.max(initial=0)))
        if (
            high <= min(size, 1_000_000)
            and a.min(initial=0) >= 0
            and b.min(initial=0) >= 0
        ):
            return _histogram(
                a.astype(np.intp, copy=False),
                b.astype(np.intp, copy=False),
                high + 1,
                False,
                keep_left,
                protected,
            )
        # A sparse dimension table can be much smaller than the fact table.
        # If it covers all left keys, only index the dimension, not both inputs.
        if 0 < len(b) <= len(a):
            index = pd.Index(b)
            if index.is_unique:
                positions = index.get_indexer(pd.Index(a))
                if positions.min(keepdims=True).item() >= 0:
                    frequencies = np.bincount(positions, minlength=len(b))
                    unused = tuple(np.flatnonzero(frequencies == 0).tolist())
                    return _Counts(
                        (),
                        unused,
                        not (frequencies > 1).any(),
                        True,
                        len(a),
                        0,
                        0,
                        None,
                    )
                del positions
            del index
    # Factorize together so the two inputs share a code space. Reserve zero
    # for missing keys, including pd.NA in nullable integer and text columns.
    codes, distinct = pd.factorize(pd.concat([left, right], ignore_index=True))
    codes += 1
    return _histogram(
        codes[: len(left)],
        codes[len(left) :],
        len(distinct) + 1,
        True,
        keep_left,
        protected,
    )


def _histogram(
    a: np.ndarray,
    b: np.ndarray,
    bins: int,
    null_bin: bool,
    keep_left: bool,
    protected: bool,
) -> _Counts:
    left = np.bincount(a, minlength=bins)
    right = np.bincount(b, minlength=bins)
    left_only = (left != 0) & (right == 0)
    right_only = (right != 0) & (left == 0)
    missing_a = tuple(np.flatnonzero(left_only[a]).tolist()) if left_only.any() else ()
    missing_b = (
        tuple(np.flatnonzero(right_only[b]).tolist()) if right_only.any() else ()
    )
    repeated_left, repeated_right = left > 1, right > 1
    many = int(np.count_nonzero(repeated_left & repeated_right))
    weights = None
    if protected and (
        (missing_a and not keep_left) or (repeated_right & ~right_only).any()
    ):
        weights = right[a]
        if keep_left:
            np.maximum(weights, 1, out=weights)
    return _Counts(
        missing_a,
        missing_b,
        not repeated_left.any(),
        not repeated_right.any(),
        int(left @ right),
        int(left[0]) * int(right[0]) if null_bin else 0,
        many,
        weights,
    )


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
    lhs, left_ints = _key_column(left, on)
    rhs, right_ints = _key_column(right, on)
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
    same_dtype = lhs.dtype == rhs.dtype
    keep_left = how in ("left", "outer")
    changes: tuple[MatchChange, ...]
    reasons = []
    if (
        not steps
        and same_dtype
        and len(left) * len(right) <= np.iinfo(np.intp).max
        and (
            pd.api.types.is_integer_dtype(lhs.dtype)
            or isinstance(lhs.dtype, pd.StringDtype)
        )
    ):
        stats = _count_typed(lhs, rhs, keep_left, bool(protect))
        edited, changes, collision = None, (), False
    else:
        a, b = _paired_keys(lhs, rhs)
        groups = _groups(b)
        keys, edited, changes, collision = _edit_keys(lhs, a, groups, steps)
        counts = Counter(keys)
        missing_a = tuple(i for i, k in enumerate(keys) if k not in groups)
        missing_b = tuple(i for i, k in enumerate(b) if k not in counts)
        stats = _Counts(
            missing_a,
            missing_b,
            len(counts) == len(keys),
            len(groups) == len(b),
            sum(n * len(groups.get(k, ())) for k, n in counts.items()),
            counts[None] * len(groups.get(None, ())),
            sum(n > 1 and len(groups.get(k, ())) > 1 for k, n in counts.items()),
            [len(groups[k]) if k in groups else int(keep_left) for k in keys]
            if protect
            else None,
        )
        if not same_dtype and not (
            lhs.dtype.kind in "OUS"
            and rhs.dtype.kind in "OUS"
            and all(
                v is None or isinstance(v, str) for values in (a, b) for v in values
            )
        ):
            reasons.append("Convert both merge keys to the same dtype before joining.")
        if (
            how in ("outer", "right")
            and missing_b
            and lhs.dtype.kind == "O"
            and any(isinstance(v, int) and abs(v) >= 2**53 for v in a)
        ):
            reasons.append(
                "Convert large object IDs to nullable integers or text to avoid rounding."
            )
    expected = stats.matches + (len(stats.unmatched_left) if keep_left else 0)
    if how in ("right", "outer"):
        expected += len(stats.unmatched_right)
    expanded = stats.matches - (len(left) - len(stats.unmatched_left))
    if stats.nulls:
        reasons.append("Missing keys match each other.")
    if stats.many:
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
        if relation.startswith("1") and not stats.left_unique:
            reasons.append("Left keys must be unique.")
        if relation.endswith("1") and not stats.right_unique:
            reasons.append("Right keys must be unique.")
    totals: dict[str, MergeTotal] = {}
    for name in protect:
        if not isinstance(name, str) or name not in left:
            raise KeyError(name)
        if name == on or name in overlap:
            raise ValueError("Protect a non-key column unique to the left table")
        column = left[name]
        before = _total(column)
        total = MergeTotal(
            before,
            before if stats.weights is None else _total(column, stats.weights),
            _total(column.take(sorted(reassigned))) if reassigned else Decimal(0),
        )
        totals[name] = total
    if any(total.before != total.after for total in totals.values()):
        reasons.append("A protected total would change.")
    return MergePreview(
        on,
        how,
        expected,
        stats.unmatched_left,
        stats.unmatched_right,
        stats.nulls,
        stats.many,
        expanded,
        changes,
        tuple(reasons),
        tuple(totals.items()),
        _snapshot(left),
        _snapshot(right),
        edited,
        left_ints and right_ints,
    )
