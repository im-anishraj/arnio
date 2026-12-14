"""Actionable, local DataFrame inspection without exporting source values."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from html import escape
from typing import TYPE_CHECKING, Any

import pandas as pd

from arnio._guard import preview_keys
from arnio._protection import preserve_unique
from arnio._reporting import _page, _table
from arnio.adapt._pandas import _dense_column
from arnio.clean._preview import _check_frame, preview
from arnio.profile._engine import _profile

if TYPE_CHECKING:
    from arnio.clean._preview import CleaningPreview


@dataclass(frozen=True)
class Finding:
    severity: str
    issue: str
    column: str | None
    count: int
    advice: str
    code: str


@dataclass(frozen=True)
class Inspection:
    """The public report contains aggregate counts, column names and code only."""

    rows: int
    columns: int
    quality_score: float
    findings: tuple[Finding, ...]
    _stats: tuple[tuple[str, str, int, int], ...] = field(repr=False)
    _steps: tuple[tuple[str, tuple[str, ...]], ...] = field(repr=False)
    _key: str | None = field(repr=False)

    @property
    def passed(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)

    def preview(self, frame: pd.DataFrame) -> CleaningPreview:
        """Review all proposed edits together. Never apply them automatically."""
        return preview(
            frame,
            [
                (name, {"columns": list(cols)} if cols else {})
                for name, cols in self._steps
            ],
            key=self._key
            if any(self._key in cols for _, cols in self._steps)
            else None,
            protect=[preserve_unique(self._key)] if self._key is not None else [],
        )

    def summary(self) -> dict[str, Any]:
        return {
            "rows": self.rows,
            "columns": self.columns,
            "quality_score": self.quality_score,
            "passed": self.passed,
            "findings": [asdict(f) for f in self.findings],
            "profiles": [
                {"column": name, "dtype": dtype, "missing": nulls, "distinct": distinct}
                for name, dtype, nulls, distinct in self._stats
            ],
        }

    def to_json(self) -> str:
        return json.dumps(self.summary(), indent=2, allow_nan=False)

    def _headline(self) -> str:
        return (
            f"{self.rows:,} rows · {self.columns:,} columns · "
            f"{len(self.findings)} {'finding' if len(self.findings) == 1 else 'findings'} · "
            f"{'Errors found' if not self.passed else 'Review suggested' if self.findings else 'No findings'}"
        )

    def report(self) -> str:
        return "\n".join(
            [
                self._headline(),
                *(
                    f"{f.severity.upper()} {f.issue} ({f.count})"
                    + (f" in {f.column!r}" if f.column is not None else "")
                    + f" — {f.advice}"
                    for f in self.findings
                ),
            ]
        )

    def to_html(self) -> str:
        sections = [
            "<h2>Findings</h2><p>Expand a finding to review it with <code>df</code> and "
            "<code>import arnio as ar</code>.</p>"
            if self.findings
            else "<p>No findings.</p>"
        ]
        for f in self.findings:
            scope = f" · {escape(f.column)}" if f.column is not None else ""
            sections.append(
                f"<details><summary>{f.severity.upper()} · {escape(f.issue)}{scope} · {f.count:,}</summary>"
                f"<p>{escape(f.advice)}</p><pre><code>{escape(f.code)}</code></pre></details>"
            )
        sections.append("<h2>Column profiles</h2>")
        sections.append(_table(("Column", "Type", "Missing", "Distinct"), self._stats))
        return _page("Data inspection", self._headline(), "".join(sections))


def inspect(frame: pd.DataFrame, *, key: str | None = None) -> Inspection:
    """Rank issues and suggest reviewable next steps. An optional key must be unique."""
    _check_frame(frame)
    if key is not None and key not in frame:
        raise KeyError(key)
    report = _profile(frame, include_details=False)
    findings: list[Finding] = []
    trim: list[str] = []
    steps: list[tuple[str, tuple[str, ...]]] = []
    if not len(frame) or not len(frame.columns):
        findings.append(
            Finding(
                "error",
                "Empty dataset",
                None,
                1,
                "Check that the import returned data.",
                "df.shape",
            )
        )
    if report.duplicate_count:
        findings.append(
            Finding(
                "error",
                "Duplicate rows",
                None,
                report.duplicate_count,
                "Verify that repeated rows are accidental before removing them.",
                "ar.preview(df, ['drop_duplicates']).report()",
            )
        )
    if key is not None:
        invalid = pd.Series(
            [pd.isna(v) or (isinstance(v, str) and not v.strip()) for v in frame[key]],
            index=frame.index,
            dtype=bool,
        )
        keys = _dense_column(frame[key])
        repeated = keys.duplicated(keep=False) & ~invalid
        if invalid.any():
            findings.append(
                Finding(
                    "error",
                    "Missing or blank key",
                    key,
                    int(invalid.sum()),
                    "Recover these identifiers from the source.",
                    f"df[df[{key!r}].astype('string').fillna('').str.strip().eq('')]",
                )
            )
        if repeated.any():
            findings.append(
                Finding(
                    "error",
                    "Repeated key",
                    key,
                    int(repeated.sum()),
                    "Compare the records sharing each identifier.",
                    f"df[df[{key!r}].sparse.to_dense().duplicated(keep=False)]"
                    if isinstance(frame[key].dtype, pd.SparseDtype)
                    else f"df[df.duplicated(subset=[{key!r}], keep=False)]",
                )
            )
    stats = []
    for name, cp in report.columns.items():
        s = frame[name]
        stats.append((name, str(s.dtype), cp.null_count, cp.unique_count))
        if cp.null_count:
            findings.append(
                Finding(
                    "warning",
                    "Missing values",
                    name,
                    cp.null_count,
                    "Review missing rows before choosing a fill value.",
                    f"df[df[{name!r}].isna()]",
                )
            )
        if s.dtype.kind not in "OUS":
            continue
        present = s.dropna()
        types = Counter(type(x) for x in present)
        if len(types) > 1:
            findings.append(
                Finding(
                    "warning",
                    "Mixed value types",
                    name,
                    len(present) - max(types.values()),
                    "Check the less common types before converting this column.",
                    f"df[{name!r}].dropna().map(type).value_counts()",
                )
            )
        if not any(issubclass(t, str) for t in types):
            continue
        padded = sum(isinstance(x, str) and x != x.strip() for x in present)
        blank = sum(isinstance(x, str) and not x.strip() for x in present)
        if blank:
            findings.append(
                Finding(
                    "warning",
                    "Blank text",
                    name,
                    blank,
                    "Decide whether blank text represents missing data.",
                    f"df[df[{name!r}].astype('string').str.strip().eq('').fillna(False)]",
                )
            )
        if padded:
            eligible = not isinstance(s.dtype, pd.CategoricalDtype) and (
                name != key or (not blank and not cp.null_count and len(types) == 1)
            )
            if eligible:
                trim.append(name)
            if eligible and name == key:
                conflicts = preview_keys(frame, key=key, steps=["strip"]).collisions
                if conflicts:
                    findings.append(
                        Finding(
                            "error",
                            "Trimming would merge identifiers",
                            key,
                            sum(len(c.positions) for c in conflicts),
                            "Keep the original IDs until you have reviewed the conflicting records.",
                            f"ar.preview_keys(df, key={key!r}, steps=['strip']).collisions",
                        )
                    )
            guard = f", key={key!r}" if name == key else ""
            findings.append(
                Finding(
                    "warning",
                    "Surrounding whitespace",
                    name,
                    padded,
                    "Preview trimming and check for identifier collisions.",
                    f"ar.preview(df, [('strip_whitespace', {{'columns': [{name!r}]}})]{guard}).report()"
                    if eligible
                    else f"df[{name!r}].astype('string').str.strip().duplicated(keep=False)",
                )
            )
        if (
            name != key
            and len(types) == 1
            and len(present)
            and all(x.strip().isascii() and x.strip().isdigit() for x in present)
        ):
            findings.append(
                Finding(
                    "info",
                    "Digits stored as text",
                    name,
                    len(present),
                    "Keep identifiers as text, especially if they have leading zeros.",
                    f"df[{name!r}].str.len().value_counts()",
                )
            )
    if trim:
        steps.append(("strip_whitespace", tuple(trim)))
    if report.duplicate_count:
        steps.append(("drop_duplicates", ()))
    findings.sort(
        key=lambda f: (("error", "warning", "info").index(f.severity), -f.count)
    )
    return Inspection(
        len(frame),
        len(frame.columns),
        round(report.quality_score, 1),
        tuple(findings),
        tuple(stats),
        tuple(steps),
        key,
    )
