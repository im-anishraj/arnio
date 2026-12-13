"""Shared, lossless key handling for dataset comparisons and merge plans."""

from __future__ import annotations

from numbers import Integral
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from arnio.clean._preview import _check_frame

if TYPE_CHECKING:
    from collections.abc import Sequence

Key = str | int | float | None


def _keys(frame: pd.DataFrame, name: str) -> list[Key]:
    _check_frame(frame)
    if not isinstance(name, str) or not name:
        raise ValueError("Give one nonempty key column name")
    if name not in frame:
        raise KeyError(name)
    values: list[Key] = []
    for value in frame[name]:
        if pd.isna(value):
            values.append(None)
        elif isinstance(value, str):
            values.append(value)
        elif isinstance(value, Integral) and not isinstance(value, bool):
            values.append(int(value))
        elif (
            isinstance(value, (float, np.floating))
            and np.isfinite(value)
            and float(value).is_integer()
        ):
            if abs(float(value)) >= 2**53:
                raise ValueError(
                    "Large floating-point keys are ambiguous. Use exact integers or text."
                )
            values.append(int(value))
        else:
            raise ValueError("Use text or whole-number identifiers")
    return values


def _paired_keys(
    left: pd.DataFrame,
    right: pd.DataFrame,
    key: str,
) -> tuple[list[Key], list[Key]]:
    a, b = _keys(left, key), _keys(right, key)
    kinds = {type(v) for values in (a, b) for v in values if v is not None}
    if len(kinds) > 1:
        raise ValueError(
            "Use the same key type in both datasets. Convert explicitly first."
        )
    return a, b


def _groups(keys: Sequence[Key]) -> dict[Key, tuple[int, ...]]:
    grouped: dict[Key, list[int]] = {}
    for pos, value in enumerate(keys):
        grouped.setdefault(value, []).append(pos)
    return {k: tuple(rows) for k, rows in grouped.items()}
