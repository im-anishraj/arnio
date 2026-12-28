"""Predict a pandas equality join without allocating its output rows."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from heapq import nlargest
from typing import Any, Literal, TypedDict

import numpy as np
import pandas as pd

from arnio._guard import _EDITS
from arnio._matching import Key, _groups, _key_column, _keys, _paired_keys
from arnio._protection import ProtectionError, _total
from arnio.clean._preview import _snapshot, _unchanged

_JoinKey = tuple[Key, ...]
_Steps = Sequence[str] | Mapping[str, Sequence[str]]
_MatchRequirement = Literal["left", "right", "both"]


class _SideCoverage(TypedDict):
    total: int
    matched: int
    unmatched: int
    rate: float | None


def _coverage(total: int, unmatched: int) -> _SideCoverage:
    matched = total - unmatched
    return {
        "total": total,
        "matched": matched,
        "unmatched": unmatched,
        "rate": matched / total if total else None,
    }


def _format_coverage(side: _SideCoverage) -> str:
    rate = side["rate"]
    percentage = "N/A" if rate is None else f"{rate:.2%}"
    # Rounding must never hide a small number of matches or misses.
    if percentage == "100.00%" and side["unmatched"]:
        percentage = ">99.99%"
    elif percentage == "0.00%" and side["matched"]:
        percentage = "<0.01%"
    return f"{side['matched']:,}/{side['total']:,} ({percentage})"


@dataclass(frozen=True)
class MatchChange:
    """A left row gained, lost or switched matches at a particular edit."""

    step: int
    operation: str
    left_position: int
    before: tuple[int, ...]
    after: tuple[int, ...]
    column: str | None = field(default=None, repr=False)

    @property
    def kind(self) -> str:
        return (
            "gained" if not self.before else "lost" if not self.after else "reassigned"
        )


@dataclass(frozen=True)
class MergeTotal:
    """Weighted totals and original amounts on reassigned or unmatched left rows."""

    before: Decimal
    after: Decimal
    reassigned: Decimal
    unmatched: Decimal = field(default=Decimal(0), repr=False)


@dataclass(frozen=True, eq=False)
class MergePreview:
    """An auditable join plan. Positions refer to the two original DataFrames."""

    on: str | tuple[str, ...]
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
    _edited: dict[str, pd.Series] | None = field(repr=False)
    _integers: bool = field(default=False, repr=False)
    require_match: _MatchRequirement | None = field(default=None, repr=False)

    @property
    def totals(self) -> dict[str, MergeTotal]:
        return dict(self._totals)

    @property
    def coverage(self) -> dict[str, _SideCoverage]:
        """Per-side input rows with a match after edits. Empty sides have no rate."""
        return {
            "left": _coverage(len(self._left), len(self.unmatched_left)),
            "right": _coverage(len(self._right), len(self.unmatched_right)),
        }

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

    def summary(self, *, include_coverage: bool = False) -> dict[str, Any]:
        """Aggregate diagnostics only. Opt in to match rates and the match policy."""
        summary: dict[str, Any] = {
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
        if include_coverage:
            summary["coverage"] = self.coverage
            summary["require_match"] = self.require_match
        return summary

    def to_json(self, *, include_coverage: bool = False) -> str:
        return json.dumps(self.summary(include_coverage=include_coverage), indent=2)

    def diagnostics(self, *, limit: int = 5) -> dict[str, Any]:
        """Show the largest problem groups using original zero-based positions.

        Build indexes only on request. The limit bounds both groups per issue
        and positions per side. Counts always describe the complete group.
        """
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be a positive integer")
        names = (self.on,) if isinstance(self.on, str) else self.on
        edits = self._edited or {}
        left = _groups(
            zip(*(_keys(edits.get(c, self._left[c])) for c in names), strict=True)
        )
        right = _groups(zip(*(_keys(self._right[c]) for c in names), strict=True))

        def sample(key: _JoinKey) -> dict[str, Any]:
            a, b = left.get(key, ()), right.get(key, ())
            return {
                "left_positions": a[:limit],
                "right_positions": b[:limit],
                "left_count": len(a),
                "right_count": len(b),
                "matched_rows": len(a) * len(b),
                "extra_rows": len(a) * max(0, len(b) - 1),
            }

        def duplicates(groups: dict[_JoinKey, tuple[int, ...]]) -> list[dict[str, Any]]:
            keys = (k for k, rows in groups.items() if len(rows) > 1)
            return [
                sample(k) for k in nlargest(limit, keys, key=lambda k: len(groups[k]))
            ]

        def expansions(*, many: bool) -> list[dict[str, Any]]:
            keys = (
                k
                for k, rows in left.items()
                if (not many or len(rows) > 1) and len(right.get(k, ())) > 1
            )
            largest = nlargest(
                limit, keys, key=lambda k: len(left[k]) * (len(right[k]) - 1)
            )
            return [sample(k) for k in largest]

        missing = (k for k in left if None in k and k in right)
        return {
            "coverage": self.coverage,
            "unmatched_left": self.unmatched_left[:limit],
            "unmatched_right": self.unmatched_right[:limit],
            "duplicate_left": duplicates(left),
            "duplicate_right": duplicates(right),
            "expansions": expansions(many=False),
            "many_to_many": expansions(many=True) if self.many_to_many_keys else [],
            "null_matches": [
                sample(k)
                for k in nlargest(
                    limit, missing, key=lambda k: len(left[k]) * len(right[k])
                )
            ],
        }

    def report(self) -> str:
        """Include amounts for explicitly protected columns, never raw keys."""
        counts = self.summary()
        coverage = self.coverage
        lines = [
            f"Left rows: {len(self._left):,}   Right rows: {len(self._right):,}",
            f"Match coverage: left {_format_coverage(coverage['left'])}   right {_format_coverage(coverage['right'])}",
            f"Expected rows: {self.expected_rows:,}   Extra matches: {self.expanded_rows:,}",
            f"Unmatched left: {len(self.unmatched_left):,}   Unmatched right: {len(self.unmatched_right):,}",
            f"Null matches: {self.null_matches:,}   Many-to-many keys: {self.many_to_many_keys:,}",
            f"Changed matches: {len(self.changes):,}   Reassignments: {counts['reassignments']:,}",
        ]
        if self.require_match is not None:
            lines.append(f"Required matches: {self.require_match}")
        if self.changes:
            first = self.changes[0]
            target = f" on {first.column!r}" if first.column is not None else ""
            lines.append(
                f"First change: step {first.step} ({first.operation}{target}), left position {first.left_position}"
            )
            lines.append(
                f"Right positions ({first.kind}, first 5): {first.before[:5]} -> {first.after[:5]}"
            )
        if self.unmatched_left:
            lines.append(
                f"Unmatched left positions (first 5): {self.unmatched_left[:5]}"
            )
        if self.unmatched_right:
            lines.append(
                f"Unmatched right positions (first 5): {self.unmatched_right[:5]}"
            )
        if self.expanded_rows or self.null_matches or self.blocked:
            lines.append(
                "Use plan.diagnostics() for unmatched rows, duplicates, expansions and null matches."
            )
        for column, total in self._totals:
            lines.append(
                f"{column!r}: {total.before} -> {total.after}   Reassigned: {total.reassigned}"
            )
            if self.unmatched_left:
                lines.append(f"Unmatched left total for {column!r}: {total.unmatched}")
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
                for name, values in self._edited.items():
                    prepared[name] = values
            on = self.on if isinstance(self.on, str) else list(self.on)
            result = prepared.merge(self._right, on=on, how=self.how)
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
            not isinstance(self.on, str)
            or self.how != "left"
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


def _key_names(on: str | Sequence[str]) -> tuple[str, ...]:
    if isinstance(on, str):
        return (on,)
    if not isinstance(on, Sequence) or isinstance(on, bytes):
        raise TypeError("Pass on as a column name or sequence of column names")
    names = tuple(on)
    if not names or any(not isinstance(name, str) or not name for name in names):
        raise ValueError("Give one or more nonempty key column names")
    if len(set(names)) != len(names):
        raise ValueError("Merge key column names must be distinct")
    return names


def _edit_steps(names: tuple[str, ...], steps: _Steps) -> list[tuple[str, str]]:
    if isinstance(steps, Mapping):
        selected = steps
    else:
        if isinstance(steps, (str, bytes)) or not isinstance(steps, Sequence):
            raise TypeError(
                "Pass steps as a sequence or a mapping of key columns to edits"
            )
        if len(names) > 1 and steps:
            raise ValueError("Specify steps by column for composite merge keys")
        selected = {names[0]: steps}
    edits = []
    for name, operations in selected.items():
        if name not in names:
            raise ValueError(f"Edit column {name!r} must be a merge key")
        if isinstance(operations, (str, bytes)) or not isinstance(operations, Sequence):
            raise TypeError("Pass steps for each key as a sequence of edits")
        for op in operations:
            if not isinstance(op, str) or op not in _EDITS:
                raise ValueError(
                    "Use strip, lower, casefold or unpad_digits for merge keys"
                )
            edits.append((name, op))
    return edits


def _edit_keys(
    frame: pd.DataFrame,
    names: tuple[str, ...],
    keys: list[_JoinKey],
    right: dict[_JoinKey, tuple[int, ...]],
    steps: list[tuple[str, str]],
) -> tuple[list[_JoinKey], dict[str, pd.Series] | None, tuple[MatchChange, ...], bool]:
    changes: list[MatchChange] = []
    current = keys
    collision = False
    for number, (name, op) in enumerate(steps, 1):
        index = names.index(name)
        updated: list[_JoinKey] = []
        for pos, key in enumerate(current):
            value = key[index]
            if value is None:
                updated.append(key)
                continue
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Key edits require nonblank text or missing values")
            new = _EDITS[op](value)
            if value == new:
                updated.append(key)
                continue
            changed = (*key[:index], new, *key[index + 1 :])
            updated.append(changed)
            old_rows, new_rows = right.get(key, ()), right.get(changed, ())
            if old_rows or new_rows:
                column = name if len(names) > 1 else None
                changes.append(MatchChange(number, op, pos, old_rows, new_rows, column))
        # Repeated components in different groups are safe. Only combining
        # distinct complete keys loses identity.
        collision |= len(set(updated)) < len(set(current))
        current = updated
    edited = {}
    for name in dict.fromkeys(name for name, _ in steps):
        index = names.index(name)
        if all(a[index] == b[index] for a, b in zip(keys, current, strict=True)):
            continue
        series = frame[name]
        if isinstance(series.dtype, pd.CategoricalDtype):
            raise ValueError("Convert categorical keys to strings before editing")
        values = series.copy(deep=True)
        values.iloc[:] = [
            k[index] if k[index] is not None else raw
            for k, raw in zip(current, series, strict=True)
        ]
        if values.dtype != series.dtype:
            raise ValueError("The key dtype cannot represent this edit")
        edited[name] = values
    return current, edited or None, tuple(changes), collision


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


def _paired_rows(
    left: pd.DataFrame, right: pd.DataFrame, columns: tuple[str, ...]
) -> tuple[list[_JoinKey], list[_JoinKey], bool, bool]:
    """Normalize columns independently to avoid coercion across key components."""
    a_columns: list[list[Key]] = []
    b_columns: list[list[Key]] = []
    large_object = False
    incompatible = False
    for name in columns:
        lhs, rhs = left[name], right[name]
        try:
            a, b = _paired_keys(lhs, rhs)
        except ValueError as exc:
            if len(columns) == 1:
                raise
            raise ValueError(f"Merge column {name!r}: {exc}") from exc
        a_columns.append(a)
        b_columns.append(b)
        # Never infer a common numeric dtype. pandas can round large IDs.
        if lhs.dtype != rhs.dtype and not (
            lhs.dtype.kind in "OUS"
            and rhs.dtype.kind in "OUS"
            and all(
                v is None or isinstance(v, str) for values in (a, b) for v in values
            )
        ):
            incompatible = True
        if lhs.dtype.kind == "O" and any(
            isinstance(v, int) and abs(v) >= 2**53 for v in a
        ):
            large_object = True
    return (
        list(zip(*a_columns, strict=True)),
        list(zip(*b_columns, strict=True)),
        incompatible,
        large_object,
    )


def _count_rows(
    keys: list[_JoinKey], right_keys: list[_JoinKey], keep_left: bool, protected: bool
) -> _Counts:
    """Weight each source row by the frequency of its complete right key."""
    left = Counter(keys)
    right = Counter(right_keys)
    return _Counts(
        tuple(i for i, k in enumerate(keys) if k not in right),
        tuple(i for i, k in enumerate(right_keys) if k not in left),
        len(left) == len(keys),
        len(right) == len(right_keys),
        sum(n * right[k] for k, n in left.items()),
        sum(n * right[k] for k, n in left.items() if None in k),
        sum(n > 1 and right[k] > 1 for k, n in left.items()),
        [right.get(k, int(keep_left)) for k in keys] if protected else None,
    )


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


def _encode_key_pair(
    left: pd.Series, right: pd.Series, n_left: int, size: int
) -> tuple[np.ndarray, np.ndarray, int, np.ndarray | None, np.ndarray | None]:
    """Map one matched-dtype column pair into nonnegative integer codes."""
    dtype = left.dtype
    if isinstance(dtype, np.dtype) and dtype.kind in "iu":
        # Read backing arrays directly to avoid copying read-only Series views.
        a, b = np.asarray(left.array), np.asarray(right.array)
        low = min(int(a.min(initial=0)), int(b.min(initial=0)))
        high = max(int(a.max(initial=0)), int(b.max(initial=0)))
        if low >= 0 and high <= min(size, 1_000_000):
            return (
                a.astype(np.int64, copy=False),
                b.astype(np.int64, copy=False),
                high + 1,
                None,
                None,
            )
    codes, distinct = pd.factorize(pd.concat([left, right], ignore_index=True))
    missing = codes < 0
    if missing.any():
        # Reserve zero for missing values so partial-null keys stay distinct.
        codes += 1
        packed = codes.astype(np.int64, copy=False)
        return (
            packed[:n_left],
            packed[n_left:],
            len(distinct) + 1,
            missing[:n_left],
            missing[n_left:],
        )
    packed = codes.astype(np.int64, copy=False)
    return packed[:n_left], packed[n_left:], max(1, len(distinct)), None, None


def _count_typed_composite(
    left: pd.DataFrame,
    right: pd.DataFrame,
    columns: tuple[str, ...],
    keep_left: bool,
    protected: bool,
) -> _Counts | None:
    """Count unedited, matched-dtype composite keys without building row tuples."""
    n_left, n_right = len(left), len(right)
    size = n_left + n_right
    if not size:
        return _Counts((), (), True, True, 0, 0, 0, None)
    null_a: np.ndarray | None = None
    null_b: np.ndarray | None = None
    non_const: list[tuple[np.ndarray, np.ndarray, int]] = []
    for name in columns:
        c_a, c_b, radix, miss_a, miss_b = _encode_key_pair(
            left[name], right[name], n_left, size
        )
        if miss_a is not None:
            null_a = miss_a.copy() if null_a is None else (null_a | miss_a)
        if miss_b is not None:
            null_b = miss_b.copy() if null_b is None else (null_b | miss_b)
        if radix > 1:
            non_const.append((c_a, c_b, radix))
    null_mask = (null_a, null_b) if null_a is not None and null_b is not None else None
    if not non_const:
        return _histogram(
            np.zeros(n_left, dtype=np.intp),
            np.zeros(n_right, dtype=np.intp),
            1,
            False,
            keep_left,
            protected,
            null_mask=null_mask,
        )
    limit = min(size, 1_000_000)
    product = 1
    for _, _, radix in non_const:
        product *= radix
        if product > limit:
            break
    if product <= limit:
        acc_a = np.array(non_const[0][0], dtype=np.intp, copy=True)
        acc_b = np.array(non_const[0][1], dtype=np.intp, copy=True)
        for c_a, c_b, radix in non_const[1:]:
            acc_a *= radix
            acc_a += c_a
            acc_b *= radix
            acc_b += c_b
        return _histogram(
            acc_a, acc_b, product, False, keep_left, protected, null_mask=null_mask
        )
    # Pack multiple columns into int64, compacting via factorize before overflow.
    acc = np.empty(size, dtype=np.int64)
    acc[:n_left] = non_const[0][0]
    acc[n_left:] = non_const[0][1]
    acc_radix = non_const[0][2]
    max_int64 = 2**63 - 1
    for c_a, c_b, radix in non_const[1:]:
        if acc_radix * radix > max_int64:
            acc, distinct = pd.factorize(acc)
            acc = acc.astype(np.int64, copy=False)
            acc_radix = max(1, len(distinct))
            if acc_radix * radix > max_int64:
                return None
        acc *= radix
        acc[:n_left] += c_a
        acc[n_left:] += c_b
        acc_radix *= radix
    codes, distinct = pd.factorize(acc)
    packed = codes.astype(np.intp, copy=False)
    return _histogram(
        packed[:n_left],
        packed[n_left:],
        max(1, len(distinct)),
        False,
        keep_left,
        protected,
        null_mask=null_mask,
    )


def _histogram(
    a: np.ndarray,
    b: np.ndarray,
    bins: int,
    null_bin: bool,
    keep_left: bool,
    protected: bool,
    *,
    null_mask: tuple[np.ndarray, np.ndarray] | None = None,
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
    null_count = int(left[0]) * int(right[0]) if null_bin else 0
    if null_mask is not None:
        null_a, null_b = null_mask
        if null_a.any() and null_b.any():
            null_bins = np.zeros(bins, dtype=bool)
            null_bins[a[null_a]] = True
            null_count = int(left[null_bins] @ right[null_bins])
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
        null_count,
        many,
        weights,
    )


def preview_merge(
    left: pd.DataFrame,
    right: pd.DataFrame,
    *,
    on: str | Sequence[str],
    how: Literal["left", "inner", "right", "outer"] = "left",
    steps: _Steps = (),
    protect: Sequence[str] = (),
    validate: str | None = None,
    max_rows: int | None = None,
    require_match: _MatchRequirement | None = None,
) -> MergePreview:
    """Forecast a pandas join on one or more shared columns.

    For composite keys, pass left-side edits by column, e.g.
    ``steps={"sku": ["strip"]}``. Edits run in mapping order. Each step
    checks the complete key against the original right rows.

    Set ``require_match`` to "left", "right" or "both" to block unmatched
    input rows on the selected sides, even if the join would drop those rows.
    The default leaves unmatched rows for review. Coverage counts each input
    row once. Protected totals include the original value on unmatched left rows.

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
    if require_match is not None:
        if not isinstance(require_match, str):
            raise TypeError("require_match must be a string or None")
        if require_match not in ("left", "right", "both"):
            raise ValueError("Use left, right, both or None for require_match")
    if isinstance(protect, (str, bytes)) or not isinstance(protect, Sequence):
        raise TypeError("Pass protect as a sequence of names")
    columns = _key_names(on)
    edits = _edit_steps(columns, steps)
    lhs, left_ints = _key_column(left, columns[0])
    rhs, right_ints = _key_column(right, columns[0])
    for name in columns:
        if name not in left or name not in right:
            raise KeyError(name)
        if name in left.index.names or name in right.index.names:
            raise ValueError("The merge key must not also be an index name")
    overlap = (set(left.columns) & set(right.columns)) - set(columns)
    names = [c + "_x" if c in overlap else c for c in left.columns]
    names += [
        c + "_y" if c in overlap else c for c in right.columns if c not in columns
    ]
    if len(set(names)) != len(names):
        raise ValueError(
            "Merge suffixes would create duplicate columns. Rename the overlapping columns."
        )
    keep_left = how in ("left", "outer")
    changes: tuple[MatchChange, ...] = ()
    edited = None
    collision = False
    reasons = []
    stats: _Counts | None = None
    if (
        not edits
        and len(left) * len(right) <= np.iinfo(np.intp).max
        and all(
            left[c].dtype == right[c].dtype
            and (
                pd.api.types.is_integer_dtype(left[c].dtype)
                or isinstance(left[c].dtype, pd.StringDtype)
            )
            for c in columns
        )
    ):
        stats = (
            _count_typed(lhs, rhs, keep_left, bool(protect))
            if len(columns) == 1
            else _count_typed_composite(left, right, columns, keep_left, bool(protect))
        )
    if stats is None:
        keys, right_keys, incompatible, large_object = _paired_rows(
            left, right, columns
        )
        if edits:
            keys, edited, changes, collision = _edit_keys(
                left, columns, keys, _groups(right_keys), edits
            )
        stats = _count_rows(keys, right_keys, keep_left, bool(protect))
        del keys, right_keys
        if incompatible:
            reasons.append("Convert both merge keys to the same dtype before joining.")
        if how in ("outer", "right") and stats.unmatched_right and large_object:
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
    if require_match in ("left", "both") and stats.unmatched_left:
        reasons.append("Every left row must match a right row.")
    if require_match in ("right", "both") and stats.unmatched_right:
        reasons.append("Every right row must match a left row.")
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
        if name in columns or name in overlap:
            raise ValueError("Protect a non-key column unique to the left table")
        column = left[name]
        before = _total(column)
        # Use the original left positions regardless of output order or weighting.
        unmatched = Decimal(0)
        if stats.unmatched_left:
            unmatched = (
                before
                if len(stats.unmatched_left) == len(left)
                else _total(column.take(stats.unmatched_left))
            )
        total = MergeTotal(
            before,
            before if stats.weights is None else _total(column, stats.weights),
            _total(column.take(sorted(reassigned))) if reassigned else Decimal(0),
            unmatched=unmatched,
        )
        totals[name] = total
    if any(total.before != total.after for total in totals.values()):
        reasons.append("A protected total would change.")
    return MergePreview(
        columns[0] if len(columns) == 1 else columns,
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
        require_match=require_match,
    )
