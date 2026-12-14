"""Business rules evaluated against the original rows at every cleaning step."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal, DecimalException, Inexact, localcontext
from numbers import Integral, Real
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from arnio.exceptions import ArnioError

if TYPE_CHECKING:
    from collections.abc import Sequence


class ProtectionError(ArnioError, ValueError):
    """Applying a preview would violate a protection."""


@dataclass(frozen=True)
class Protection:
    """A reusable check. Column names always refer to the input."""

    rule: str
    column: str | None = None
    limit: float | None = None

    def __post_init__(self) -> None:
        if self.rule == "max_row_loss":
            if (
                self.column is not None
                or not isinstance(self.limit, (int, float))
                or isinstance(self.limit, bool)
                or not 0 <= self.limit <= 1
            ):
                raise ValueError("Use a fraction between 0 and 1 for max_row_loss")
        elif self.rule in ("preserve_sum", "preserve_unique", "no_new_nulls"):
            if (
                not isinstance(self.column, str)
                or not self.column
                or self.limit is not None
            ):
                raise ValueError("Give one column name")
        else:
            raise ValueError("Unknown protection rule")


def preserve_sum(column: str) -> Protection:
    """Keep the sum of the nonmissing finite numbers in a column."""
    return Protection("preserve_sum", column)


def preserve_unique(column: str) -> Protection:
    """Require unique values at input and after every step."""
    return Protection("preserve_unique", column)


def no_new_nulls(column: str) -> Protection:
    """Forbid an existing nonmissing cell from becoming missing."""
    return Protection("no_new_nulls", column)


def max_row_loss(fraction: float) -> Protection:
    """Limit the cumulative fraction of input rows removed."""
    return Protection("max_row_loss", limit=fraction)


def protect(*rules: Protection) -> tuple[Protection, ...]:
    """Bundle checks for reuse with preview(..., protect=rules)."""
    if not all(isinstance(rule, Protection) for rule in rules):
        raise TypeError(
            "Use preserve_sum, preserve_unique, no_new_nulls or max_row_loss"
        )
    return tuple(dict.fromkeys(rules))


@dataclass(frozen=True)
class Violation:
    """First breach of a rule. Step zero denotes the input."""

    step: int
    operation: str
    rule: str
    column: str | None
    reason: str


def _total(
    series: pd.Series, weights: Sequence[int] | np.ndarray | None = None
) -> Decimal:
    """Avoid NumPy integer overflow and binary accumulation of decimal amounts."""
    if series.dtype.kind in "iu" and pd.api.types.is_integer_dtype(series.dtype):
        dtype = np.uint64 if series.dtype.kind == "u" else np.int64
        values = (
            series.to_numpy(copy=False)
            if isinstance(series.dtype, np.dtype)
            else series.to_numpy(dtype=dtype, na_value=0)
        )
        if not len(values):
            return Decimal(0)
        # Bound the sum of absolute products first. A final sum in range alone
        # would not guarantee that each intermediate product fits in int64.
        limit = max(abs(int(values.min())), abs(int(values.max())))
        factors = None if weights is None else np.asarray(weights, dtype=np.int64)
        if factors is not None:
            limit *= int(np.max(factors))
        if limit * len(values) <= 2**63 - 1:
            if factors is None:
                return Decimal(int(values.sum(dtype=np.int64)))
            return Decimal(int(values.astype(np.int64, copy=False) @ factors))
        # Python integers also cover unsigned IDs and sums larger than int64.
        if factors is None:
            return Decimal(sum(values.tolist()))
        return Decimal(
            sum(int(v) * int(w) for v, w in zip(values, factors, strict=True))
        )

    total = Decimal(0)
    with localcontext() as context:
        context.prec = 80
        context.traps[Inexact] = True
        for i, value in enumerate(series):
            if pd.isna(value):
                continue
            if isinstance(value, bool):
                raise ValueError("A protected total requires numeric values")
            if isinstance(value, Integral):
                amount = Decimal(int(value))
            elif isinstance(value, Decimal):
                amount = value
            elif isinstance(value, Real) and math.isfinite(value):
                amount = Decimal(str(value))
            else:
                raise ValueError(
                    "A protected total requires finite numbers or missing values"
                )
            if not amount.is_finite():
                raise ValueError("A protected total requires finite numbers")
            try:
                total += amount * (int(weights[i]) if weights is not None else 1)
            except DecimalException as exc:
                raise ValueError("Cannot compute the protected total exactly") from exc
    return total


class _Checks:
    """Track renames and retain the first failure even if a later step repairs it."""

    def __init__(self, source: pd.DataFrame, rules: Sequence[Protection]) -> None:
        if isinstance(rules, (str, bytes)):
            raise TypeError("Pass a sequence of protection rules")
        self.rows = len(source)
        self.names = {rule: rule.column for rule in protect(*rules)}
        self.totals: dict[Protection, Decimal] = {}
        self.failures: dict[Protection, Violation] = {}
        for rule, name in self.names.items():
            if name is None:
                continue
            if name not in source:
                raise KeyError(name)
            if rule.rule == "preserve_sum":
                self.totals[rule] = _total(source[name])
            if rule.rule == "preserve_unique" and not source[name].is_unique:
                self.failures[rule] = Violation(
                    0, "input", rule.rule, name, "duplicate values"
                )

    def check(
        self,
        number: int,
        operation: str,
        before: pd.DataFrame,
        after: pd.DataFrame,
        renames: tuple[tuple[str, str], ...],
    ) -> None:
        for rule, old in self.names.items():
            if rule in self.failures:
                continue
            reason = ""
            if old is None:
                removed = self.rows - len(after)
                if removed > Decimal(str(rule.limit)) * self.rows:
                    reason = "row loss exceeds the limit"
            else:
                name = dict(renames).get(old, old)
                self.names[rule] = name
                if name not in after:
                    reason = "protected column removed"
                elif rule.rule == "preserve_unique" and not after[name].is_unique:
                    reason = "duplicate values"
                elif rule.rule == "preserve_sum":
                    try:
                        if _total(after[name]) != self.totals[rule]:
                            reason = "total changed"
                    except ValueError:
                        reason = "invalid numeric values"
                # The only row-changing built-ins are pure filters.
                elif (
                    rule.rule == "no_new_nulls"
                    and len(before) == len(after)
                    and (
                        before[old].notna().to_numpy() & after[name].isna().to_numpy()
                    ).any()
                ):
                    reason = "new missing values"
            if reason:
                self.failures[rule] = Violation(
                    number, operation, rule.rule, rule.column, reason
                )
