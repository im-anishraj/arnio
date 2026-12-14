"""Data Doctor checks. Keep suggestions local and avoid exporting source values."""

from __future__ import annotations

import re
from typing import Literal

import pandas as pd

from arnio._inspect import Finding
from arnio.adapt._pandas import _dense_column
from arnio.schema import Email

_EMAIL = re.compile(r"(?:^|_)e_?mail(?:_?address)?$")
_IDENTIFIER = re.compile(
    r"(?:^|_)(?:id|identifier|code|zip|zipcode|postal_code|phone|phone_number|sku)$"
)
_FINITE = "s = s[s.abs() != float('inf')]"


def _numeric_checks(series: pd.Series, name: str, text: bool) -> list[Finding]:
    """Treat numeric text as a candidate for analysis only, never edit it."""
    findings: list[Finding] = []
    source = f"df[{name!r}]"
    if isinstance(series.dtype, pd.SparseDtype):
        series = _dense_column(series)
        source += ".sparse.to_dense()"
    values = series.dropna()
    if not len(values):
        return findings
    source += ".dropna()"
    if text:
        # Codes with significant leading zeros are not measurements.
        if values.str.match(r"^\s*0[0-9]").any():
            return findings
        values = pd.to_numeric(values, errors="coerce")
        bad = int(values.isna().sum())
        if bad:
            if bad * 5 <= len(values):
                findings.append(
                    Finding(
                        "warning",
                        "Mixed numeric text",
                        name,
                        bad,
                        "Review tokens that failed numeric parsing before converting this column.",
                        f"s = {source}\ns[pd.to_numeric(s, errors='coerce').isna()]",
                    )
                )
            return findings
        source = f"pd.to_numeric({source}, errors='coerce')"
    # Do not round large whole numbers into the same float during interpolation.
    if values.dtype.kind in "iu" and (
        int(values.max()) > 2**53 or int(values.min()) < -(2**53)
    ):
        return findings
    if values.dtype.kind == "O" and any(
        isinstance(value, int) and abs(value) > 2**53 for value in values
    ):
        return findings
    numbers = values.astype("float64")
    setup = f"s = {source}.astype('float64')"
    infinite = numbers.abs() == float("inf")
    if infinite.any():
        findings.append(
            Finding(
                "warning",
                "Infinite values",
                name,
                int(infinite.sum()),
                "Check divisions by zero or overflow before aggregating this column.",
                f"{setup}\ns[s.abs() == float('inf')]",
            )
        )
        numbers = numbers[~infinite]
    if len(numbers) < 5 or numbers.abs().max() > 2**53:
        return findings
    q1, q3 = numbers.quantile([0.25, 0.75])
    margin = 1.5 * (q3 - q1)
    count = int((~numbers.between(q1 - margin, q3 + margin)).sum())
    if count:
        findings.append(
            Finding(
                "warning",
                "Potential outliers",
                name,
                count,
                "Review values beyond the 1.5 IQR fences. Unusual values may be genuine.",
                f"{setup}\n{_FINITE}\nq1, q3 = s.quantile([0.25, 0.75])\n"
                "margin = 1.5 * (q3 - q1)\ns[~s.between(q1 - margin, q3 + margin)]",
            )
        )
    return findings


def diagnose_column(
    series: pd.Series,
    name: str,
    *,
    key: str | None,
    distinct: int,
    memory: int,
) -> tuple[list[Finding], int]:
    """Return column findings and measured savings from one candidate dtype."""
    findings = []
    label = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    label = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    kind = series.dtype.kind
    category = isinstance(series.dtype, pd.CategoricalDtype)
    inferred = pd.api.types.infer_dtype(series, skipna=True) if kind in "OUS" else ""
    text = inferred == "string"
    if _EMAIL.search(label):
        pattern = Email().pattern
        bad = sum(pattern.fullmatch(str(v)) is None for v in series.dropna())
        if bad:
            findings.append(
                Finding(
                    "warning",
                    "Invalid email format",
                    name,
                    bad,
                    "Check the address format at the source. Format alone cannot confirm delivery.",
                    f"s = df[{name!r}].dropna()\ns[s.map(lambda v: ar.Email().pattern.fullmatch(str(v)) is None)]",
                )
            )
    elif (
        name != key
        and not _IDENTIFIER.search(label)
        and not category
        and (
            text
            or kind in "iuf"
            or inferred in ("integer", "floating", "mixed-integer-float")
        )
    ):
        findings.extend(_numeric_checks(series, name, text))

    if (
        category
        or isinstance(series.dtype, pd.SparseDtype)
        or name == key
        or not distinct
    ):
        return findings, 0
    if text and distinct * 2 <= len(series):
        if series.dtype == object and series.isna().any():
            # A categorical round trip can replace None or pd.NA with float NaN.
            return findings, 0
        candidate = series.astype("category")
        expression = f"df[{name!r}].astype('category')"
        advice = "Review category semantics before converting repeated labels."
    elif kind in "iu" and getattr(series.dtype, "itemsize", 0) > 1:
        target: Literal["integer", "unsigned"] = (
            "unsigned" if kind == "u" else "integer"
        )
        candidate = pd.to_numeric(series, downcast=target)
        expression = f"pd.to_numeric(df[{name!r}], downcast={target!r})"
        advice = "Check the expected range of future values before narrowing integers."
    else:
        return findings, 0
    savings = memory - int(candidate.memory_usage(index=False, deep=True))
    if savings <= 0 or not candidate.astype(series.dtype).equals(series):
        return findings, 0
    findings.append(
        Finding(
            "info",
            "Memory opportunity",
            name,
            len(series),
            f"Using {candidate.dtype} could save {savings:,} bytes. {advice}",
            f"candidate = {expression}\ncandidate.memory_usage(index=False, deep=True)",
        )
    )
    return findings, savings
