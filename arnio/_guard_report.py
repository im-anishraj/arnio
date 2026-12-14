"""Aggregate results for humans, scripts and continuous integration."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any, Literal

from arnio._reporting import _page, _table

if TYPE_CHECKING:
    from decimal import Decimal


@dataclass(frozen=True)
class GuardFinding:
    """A failed rule or a drift limit exceeded. Never includes raw record keys."""

    rule: str
    severity: Literal["error", "warning"]
    column: str | None
    message: str
    count: int | None = None
    observed: float | None = None
    limit: float | None = None


@dataclass(frozen=True)
class GuardReport:
    """Guard outcomes. Unavailable comparisons are None, not zero."""

    rows: int
    reference_rows: int
    findings: tuple[GuardFinding, ...]
    added: int | None = None
    removed: int | None = None
    changed: int | None = None
    impact_column: str | None = None
    impact_total: Decimal | None = None

    @property
    def blocked(self) -> bool:
        return any(f.severity == "error" for f in self.findings)

    @property
    def passed(self) -> bool:
        return not self.blocked

    @property
    def requires_review(self) -> bool:
        return self.passed and bool(self.findings)

    @property
    def status(self) -> str:
        if self.blocked:
            return "BLOCKED"
        return "REVIEW" if self.findings else "PASS"

    def summary(self) -> dict[str, Any]:
        errors = sum(f.severity == "error" for f in self.findings)
        return {
            "status": self.status,
            "passed": self.passed,
            "rows": self.rows,
            "reference_rows": self.reference_rows,
            "errors": errors,
            "warnings": len(self.findings) - errors,
            "added": self.added,
            "removed": self.removed,
            "changed": self.changed,
            "impact_column": self.impact_column,
            "impact_total": str(self.impact_total)
            if self.impact_total is not None
            else None,
            "findings": [asdict(f) for f in self.findings],
        }

    def to_json(self) -> str:
        return json.dumps(self.summary(), indent=2, allow_nan=False)

    def _intro(self) -> str:
        parts = [f"Rows {self.rows:,}", f"Reference {self.reference_rows:,}"]
        if self.added is not None:
            parts.extend((f"{self.added:,} added", f"{self.removed:,} removed"))
        if self.changed is not None:
            parts.append(f"Protected records changed {self.changed:,}")
        if self.impact_column:
            total = (
                self.impact_total if self.impact_total is not None else "unavailable"
            )
            parts.append(f"Affected baseline {self.impact_column!r} = {total}")
        return " | ".join(parts)

    def report(self) -> str:
        lines = [f"ARNIO GUARD  {self.status}", self._intro()]
        for f in self.findings:
            where = f" [{f.column!r}]" if f.column else ""
            lines.append(f"{f.severity.upper()} {f.rule}{where}  {f.message}")
        return "\n".join(lines)

    def show(self) -> None:
        print(self.report())

    def to_html(self) -> str:
        table = _table(
            ("Severity", "Rule", "Column", "Finding"),
            ((f.severity, f.rule, f.column or "All", f.message) for f in self.findings),
        )
        return _page(
            f"Guard / {self.status}",
            self._intro(),
            table if self.findings else "<p>All configured checks passed.</p>",
        )
