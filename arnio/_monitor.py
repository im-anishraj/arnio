"""Learn contracts, evaluate drift and compare protected fields by business key."""

from __future__ import annotations

import math
from collections.abc import Sequence
from decimal import Decimal, DecimalException
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from arnio._contract import DataContract, DriftConfig, _Column, load_contract
from arnio._diff import _different
from arnio._drift import _distance, _kind, _profile, _validate_frame
from arnio._guard_report import GuardFinding, GuardReport
from arnio._protection import _total

if TYPE_CHECKING:
    from pathlib import Path


def _key_index(values: pd.Series, expected: str) -> pd.Index:
    """Use exact IDs, including unsigned integers and significant leading zeros."""
    if expected not in ("text", "integer") or _kind(values) != expected:
        raise ValueError("Use the same text or integer key type as the contract")
    if values.isna().any() or (expected == "text" and values.str.strip().eq("").any()):
        raise ValueError("Keys must be complete and nonblank")
    index: pd.Index = pd.Index(values)
    if not index.is_unique:
        duplicates = index.duplicated().sum()
        raise ValueError(
            f"Found {duplicates} duplicate key{'s' if duplicates != 1 else ''}"
        )
    return index


def learn(
    frame: pd.DataFrame,
    *,
    key: str | None = None,
    immutable: Sequence[str] = (),
    impact: str | None = None,
    allow_extra: bool = True,
    allow_removals: bool = False,
    drift: DriftConfig | None = None,
) -> DataContract:
    """Learn a fixed profile from approved data. Review the rules before saving."""
    _validate_frame(frame)
    if frame.empty:
        raise ValueError("Cannot learn an empty dataset")
    if isinstance(immutable, (str, bytes)) or not isinstance(immutable, Sequence):
        raise TypeError("Pass immutable as a list of column names")
    if key is not None:
        if not isinstance(key, str) or key not in frame:
            raise ValueError("Unknown key column")
        _key_index(frame[key], _kind(frame[key]))
    return DataContract(
        rows=len(frame),
        columns=tuple(_profile(frame[c], key) for c in frame),
        key=key,
        immutable=tuple(immutable),
        impact=impact,
        allow_extra=allow_extra,
        allow_removals=allow_removals,
        drift=DriftConfig() if drift is None else drift,
    )


def _drift(
    findings: list[GuardFinding],
    config: DriftConfig,
    rule: str,
    name: str | None,
    value: float,
    threshold: float | None,
    context: str = "",
) -> None:
    if threshold is None or value <= threshold:
        return
    if rule == "mean_change" and math.isclose(value, threshold, rel_tol=1e-14):
        return
    observed = value if math.isfinite(value) else None
    if observed is None:
        message = "Relative change is unbounded from the reference mean."
    elif rule == "null_increase":
        message = f"Missing rate rose by {100 * value:.4g} percentage points."
    else:
        message = f"Change of {value:.2%}."
    findings.append(
        GuardFinding(
            rule,
            config.severity,
            name,
            f"{context}{message} Limit {threshold:.2%}.",
            observed=observed,
            limit=threshold,
        )
    )


def _check_column(
    series: pd.Series,
    col: _Column,
    policy: DataContract,
    config: DriftConfig,
    findings: list[GuardFinding],
) -> None:
    name = col.name
    try:
        actual = _profile(series, policy.key, col)
    except ValueError as exc:
        findings.append(GuardFinding("invalid_values", "error", name, str(exc)))
        return
    if actual.kind != col.kind and actual.kind != "empty":
        if col.kind == "empty":
            findings.append(
                GuardFinding(
                    "new_values",
                    "warning",
                    name,
                    "The reference column was entirely missing. Review its type.",
                )
            )
        else:
            findings.append(
                GuardFinding(
                    "type_changed",
                    "error",
                    name,
                    f"Expected {col.kind}, received {actual.kind}.",
                )
            )
    if name == policy.impact and actual.missing:
        findings.append(
            GuardFinding(
                "missing_impact",
                "error",
                name,
                f"{actual.missing} amounts are missing."
                if actual.missing != 1
                else "1 amount is missing.",
                actual.missing,
            )
        )
    n, m = policy.rows, len(series)
    _drift(
        findings,
        config,
        "null_increase",
        name,
        (actual.missing * n - col.missing * m) / (n * m),
        config.max_null_increase,
        f"{col.missing / n:.2%} to {actual.missing / m:.2%}. ",
    )
    if actual.mean is not None and col.mean is not None:
        if col.mean == 0:
            delta = 0.0 if actual.mean == 0 else math.inf
        else:
            delta = abs(actual.mean - col.mean) / abs(col.mean)
            if math.isinf(delta):
                delta = abs(actual.mean / col.mean - 1)
        _drift(
            findings,
            config,
            "mean_change",
            name,
            delta,
            config.max_mean_change,
            f"Mean {col.mean:.8g} to {actual.mean:.8g}. ",
        )
    if actual.counts and col.counts:
        _drift(
            findings,
            config,
            "distribution_shift",
            name,
            _distance(col.counts, actual.counts),
            config.max_distribution_shift,
        )


def _changes(left: pd.Series, right: pd.Series) -> np.ndarray:
    """Compare aligned cells without comparing pandas index labels or rounding IDs."""
    if (
        left.dtype == right.dtype
        and left.dtype.kind != "O"
        and not isinstance(left.dtype, pd.CategoricalDtype)
    ):
        a = left.reset_index(drop=True)
        b = right.reset_index(drop=True)
        equal = a.eq(b).fillna(False) | (a.isna() & b.isna())
        return ~equal.to_numpy(dtype=bool)
    return np.fromiter(
        (_different(x, y) for x, y in zip(left.tolist(), right.tolist(), strict=True)),
        dtype=bool,
        count=len(left),
    )


def _impact(values: pd.Series) -> Decimal:
    if values.isna().any():
        raise ValueError("Affected baseline amounts must be present")
    if _kind(values) == "text":
        try:
            values = pd.Series([Decimal(x) for x in values], dtype=object)
        except DecimalException:
            raise ValueError("Invalid baseline amount") from None
    try:
        return _total(values)
    except DecimalException:
        raise ValueError("Cannot total affected amounts exactly") from None


def _compare(
    before: pd.DataFrame,
    frame: pd.DataFrame,
    index: pd.Index,
    policy: DataContract,
    findings: list[GuardFinding],
) -> tuple[int, int, int | None, Decimal | None]:
    key = policy.key
    if key is None:
        raise ValueError("A baseline comparison requires a key")
    _validate_frame(before)
    required = [key, *policy.immutable]
    if policy.impact is not None:
        required.append(policy.impact)
    if before.empty or any(name not in before for name in required):
        raise ValueError("Baseline must include records and all comparison columns")
    old = _key_index(before[key], _kind(frame[key]))
    # Some pandas versions promote signed + unsigned indexes to float.
    if old.dtype != index.dtype:
        old, index = old.astype(object), index.astype(object)
    positions = index.get_indexer(old)
    matched = positions >= 0
    removed = len(old) - int(matched.sum())
    added = len(index) - len(old) + removed
    if removed and not policy.allow_removals:
        findings.append(
            GuardFinding(
                "removed_keys",
                "error",
                key,
                f"{removed} baseline keys are absent."
                if removed != 1
                else "1 baseline key is absent.",
                removed,
            )
        )
    if not policy.immutable:
        return added, removed, None, None
    old_pos = np.flatnonzero(matched)
    new_pos = positions[matched]
    changed = np.zeros(len(old_pos), dtype=bool)
    for name in policy.immutable:
        mask = _changes(before[name].iloc[old_pos], frame[name].iloc[new_pos])
        count = int(mask.sum())
        if count:
            findings.append(
                GuardFinding(
                    "immutable_changed",
                    "error",
                    name,
                    f"Value changed on {count} matched record{'s' if count != 1 else ''}. Review the source or join.",
                    count,
                )
            )
            changed |= mask
    total = None
    if policy.impact is not None:
        total = _impact(before[policy.impact].iloc[old_pos[changed]])
    return added, removed, int(changed.sum()), total


def guard(
    frame: pd.DataFrame,
    contract: DataContract | str | Path,
    *,
    baseline: pd.DataFrame | None = None,
    drift: DriftConfig | None = None,
) -> GuardReport:
    """Check a snapshot. Immutable rules require an explicit trusted baseline."""
    policy = contract if isinstance(contract, DataContract) else load_contract(contract)
    config = policy.drift if drift is None else drift
    if not isinstance(config, DriftConfig):
        raise TypeError("Expected a DriftConfig")
    if policy.immutable and baseline is None:
        raise ValueError("Immutable columns require a trusted baseline")
    if baseline is not None and policy.key is None:
        raise ValueError("A baseline comparison requires a key")
    _validate_frame(frame)
    findings: list[GuardFinding] = []
    if frame.empty:
        findings.append(GuardFinding("empty_dataset", "error", None, "No records."))
    names = {col.name for col in policy.columns}
    if not policy.allow_extra:
        for name in frame:
            if name not in names:
                findings.append(
                    GuardFinding(
                        "extra_column", "error", str(name), "Unexpected column."
                    )
                )
    _drift(
        findings,
        config,
        "row_change",
        None,
        abs(len(frame) - policy.rows) / policy.rows,
        config.max_row_change,
    )
    index = None
    for col in policy.columns:
        if col.name not in frame:
            findings.append(
                GuardFinding(
                    "missing_column", "error", col.name, "Required column missing."
                )
            )
        elif not frame.empty:
            if col.name == policy.key:
                try:
                    index = _key_index(frame[col.name], col.kind)
                except ValueError as exc:
                    findings.append(
                        GuardFinding("invalid_key", "error", col.name, str(exc))
                    )
            else:
                _check_column(frame[col.name], col, policy, config, findings)
    added = removed = changed = total = None
    if (
        baseline is not None
        and index is not None
        and not any(
            f.rule in ("invalid_values", "missing_column", "type_changed")
            and f.column in policy.immutable
            for f in findings
        )
    ):
        added, removed, changed, total = _compare(
            baseline, frame, index, policy, findings
        )
    return GuardReport(
        len(frame),
        policy.rows,
        tuple(findings),
        added,
        removed,
        changed,
        policy.impact,
        total,
    )
