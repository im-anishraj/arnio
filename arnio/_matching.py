"""Shared, lossless key handling for dataset comparisons and merge plans."""

from __future__ import annotations

from numbers import Integral
from typing import TYPE_CHECKING, TypeVar, cast

import numpy as np
import pandas as pd

from arnio.clean._preview import _check_frame

if TYPE_CHECKING:
    from collections.abc import Hashable, Iterable

Key = str | int | float | None
_K = TypeVar("_K", bound="Hashable")


def _key_column(frame: pd.DataFrame, name: str) -> tuple[pd.Series, bool]:
    integers = _check_frame(frame)
    if not isinstance(name, str) or not name:
        raise ValueError("Give one nonempty key column name")
    if name not in frame:
        raise KeyError(name)
    return frame[name], integers


def _keys(series: pd.Series) -> list[Key]:
    if isinstance(series.dtype, np.dtype) and series.dtype.kind in "iu":
        return cast("list[Key]", series.to_numpy().tolist())
    values: list[Key] = []
    for value in series:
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


def _paired_keys(left: pd.Series, right: pd.Series) -> tuple[list[Key], list[Key]]:
    a, b = _keys(left), _keys(right)
    kinds = {type(v) for values in (a, b) for v in values if v is not None}
    if len(kinds) > 1:
        raise ValueError(
            "Use the same key type in both datasets. Convert explicitly first."
        )
    return a, b


def _groups(keys: Iterable[_K]) -> dict[_K, tuple[int, ...]]:
    grouped: dict[_K, list[int]] = {}
    for pos, value in enumerate(keys):
        grouped.setdefault(value, []).append(pos)
    return {k: tuple(rows) for k, rows in grouped.items()}
