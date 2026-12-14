"""Data Doctor combines inspection, column diagnostics and reviewable suggestions."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from html import escape
from typing import TYPE_CHECKING, Any

from arnio._diagnostics import diagnose_column
from arnio._inspect import Inspection, inspect
from arnio._reporting import _page, _table

if TYPE_CHECKING:
    import pandas as pd

_LEVELS = ("error", "warning", "info")


@dataclass(frozen=True)
class DoctorReport(Inspection):
    """Aggregate diagnostics with no row values or reference to the source frame."""

    memory_bytes: int
    _usage: tuple[tuple[int, int], ...] = field(repr=False)

    @property
    def potential_savings_bytes(self) -> int:
        return sum(saving for _, saving in self._usage)

    @property
    def potential_savings_percent(self) -> float:
        if not self.memory_bytes:
            return 0.0
        return round(100 * self.potential_savings_bytes / self.memory_bytes, 1)

    def _counts(self) -> dict[str, int]:
        totals: Counter[str] = Counter()
        for finding in self.findings:
            totals[finding.issue] += finding.count
        return {
            "duplicate_rows": totals["Duplicate rows"],
            "missing_values": totals["Missing values"],
            "invalid_emails": totals["Invalid email format"],
            "mixed_type_columns": sum(
                f.issue in ("Mixed value types", "Mixed numeric text")
                for f in self.findings
            ),
            "outliers": totals["Potential outliers"],
        }

    def summary(self) -> dict[str, Any]:
        result = super().summary()
        result.update(self._counts())
        result.update(
            memory_bytes=self.memory_bytes,
            potential_savings_bytes=self.potential_savings_bytes,
            potential_savings_percent=self.potential_savings_percent,
            severity_counts={
                level: sum(f.severity == level for f in self.findings)
                for level in _LEVELS
            },
        )
        for column, (memory, saving) in zip(
            result["profiles"], self._usage, strict=True
        ):
            column.update(memory_bytes=memory, potential_savings_bytes=saving)
        return result

    def _metrics(self) -> dict[str, str]:
        counts = self._counts()
        return {
            "Duplicate rows": f"{counts['duplicate_rows']:,}",
            "Missing cells": f"{counts['missing_values']:,}",
            "Invalid emails": f"{counts['invalid_emails']:,}",
            "Mixed columns": f"{counts['mixed_type_columns']:,}",
            "Potential outliers": f"{counts['outliers']:,}",
            "Potential savings": f"{self.potential_savings_percent:.1f}%",
        }

    def report(self) -> str:
        lines = [
            "ARNIO  /  DATA DOCTOR",
            f"{self.rows:,} rows   {self.columns:,} columns   {self.memory_bytes:,} bytes",
            "",
            *(f"{label:<24}{value:>12}" for label, value in self._metrics().items()),
            "",
        ]
        if not self.findings:
            return "\n".join([*lines, "No findings."])
        levels = Counter(f.severity for f in self.findings)
        lines.append(
            "   ".join(f"{level.upper()} {levels[level]}" for level in _LEVELS)
        )
        for f in self.findings:
            scope = f" in {f.column!r}" if f.column is not None else ""
            lines.append(
                f"{f.severity.upper()}  {f.issue}{scope} ({f.count:,})\n  {f.advice}"
            )
        return "\n".join(lines)

    def show(self) -> None:
        """Print the diagnostic summary and recommended next steps."""
        print(self.report())

    def to_html(self) -> str:
        """Return a standalone, offline report with expandable review code."""
        cards = "".join(
            f"<div><dt>{label}</dt><dd>{value}</dd></div>"
            for label, value in self._metrics().items()
        )
        content = [f'<dl class="metrics">{cards}</dl>']
        if self.findings:
            content.append(
                "<h2>Review findings</h2><p>Expand a finding for Python code. "
                "Use your original <code>df</code> with <code>import pandas as pd</code> "
                "and <code>import arnio as ar</code>.</p>"
            )
            for level, title in zip(
                _LEVELS, ("Errors", "Warnings", "Suggestions"), strict=True
            ):
                group = [f for f in self.findings if f.severity == level]
                if not group:
                    continue
                content.append(
                    f'<input type="checkbox" checked id="{level}">'
                    f'<label for="{level}">{title} ({len(group)})</label>'
                )
            for f in self.findings:
                scope = f" &middot; {escape(f.column)}" if f.column is not None else ""
                content.append(
                    f'<details class="{f.severity}"><summary><span>{f.severity.upper()}</span>'
                    f" {escape(f.issue)}{scope} ({f.count:,})</summary>"
                    f"<p>{escape(f.advice)}</p><pre><code>{escape(f.code)}</code></pre></details>"
                )
        else:
            content.append("<h2>No findings</h2>")
        content.append("<h2>Column profiles</h2>")
        content.append(
            _table(
                (
                    "Column",
                    "Type",
                    "Missing",
                    "Distinct",
                    "Bytes",
                    "Potential savings (bytes)",
                ),
                (
                    (*stats, memory, saving)
                    for stats, (memory, saving) in zip(
                        self._stats, self._usage, strict=True
                    )
                ),
            )
        )
        content.append(
            f"<p>DataFrame memory including the index is {self.memory_bytes:,} bytes. "
            f"Candidate column types could save {self.potential_savings_bytes:,} bytes. "
            "Review the suggestions before changing any data.</p>"
        )
        return _page("Data Doctor", self._headline(), "".join(content), styles=_STYLES)


_STYLES = """
.metrics{display:grid;gap:.7rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,10rem),1fr))}
.metrics div{background:#103743;color:white;padding:1rem;border-radius:.6rem}
dt{font-size:.9rem;color:#c2e7e1}dd{margin:0;font-size:1.65rem;font-weight:650;overflow-wrap:anywhere}
input{accent-color:#007463;margin:0 .3rem 0 0}label{padding-right:.7rem;cursor:pointer;white-space:nowrap}
@media(max-width:420px){label{font-size:.875rem;padding-right:.35rem}}
details:first-of-type{margin-top:1rem}details{border-left:.25rem solid var(--accent)}
.error{--accent:#a32835}.warning{--accent:#89520a}.info{--accent:#006657}
summary span{color:var(--accent);font-size:.8rem;margin-right:.5rem}
#error:not(:checked)~.error,#warning:not(:checked)~.warning,#info:not(:checked)~.info{display:none}
"""


def doctor(frame: pd.DataFrame, *, key: str | None = None) -> DoctorReport:
    """Diagnose a pandas DataFrame without editing it or saving source values.

    Supply a key to check identity and preview collisions. The report includes
    inspection findings, format and outlier checks, and measured memory options.
    Use report.preview(frame) to review suggested trim and duplicate removal steps.
    """
    base = inspect(frame, key=key)
    findings = list(base.findings)
    memory = int(frame.index.memory_usage(deep=True))
    usage = []
    for name, _, _, distinct in base._stats:
        size = int(frame[name].memory_usage(index=False, deep=True))
        memory += size
        extra, saving = diagnose_column(
            frame[name], name, key=key, distinct=distinct, memory=size
        )
        findings.extend(extra)
        usage.append((size, saving))
    findings.sort(key=lambda f: (_LEVELS.index(f.severity), -f.count))
    return DoctorReport(
        base.rows,
        base.columns,
        base.quality_score,
        tuple(findings),
        base._stats,
        base._steps,
        key,
        memory,
        tuple(usage),
    )
