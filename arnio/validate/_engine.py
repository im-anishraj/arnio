"""Validation engine — core logic for ``ar.validate(data, schema)``."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from arnio.adapt._detect import resolve_adapter
from arnio.adapt._pandas import PandasAdapter
from arnio.schema._schema import Schema
from arnio.validate._result import Issue, ValidationResult
from arnio.validate._rules import (
    check_allowed_values,
    check_column_exists,
    check_dtype_compatibility,
    check_null_constraint,
    check_per_value_validation,
    check_uniqueness,
)

if TYPE_CHECKING:
    from arnio.schema._fields import Field


def validate(
    data: Any,
    schema: Schema | dict[str, Field],
    *,
    max_errors: int | None = None,
) -> ValidationResult:
    """Validate data against a schema. Return structured results.

    **Never raises on bad data.** Returns a ``ValidationResult`` with
    all issues found. Users decide what to do with the results.

    Args:
        data: Any supported data type (pandas DataFrame, list of dicts, etc.)
        schema: A Schema instance or a dict mapping column names to Field instances.
        max_errors: Maximum displayed issues. Errors take precedence over warnings
            when space runs out. Zero still checks whether validation passed.

    Returns:
        A ValidationResult containing all validation issues.

    Raises:
        AdapterError: If the data type is not supported.
        SchemaError: If the schema definition is invalid.
    """
    if max_errors is not None and (
        isinstance(max_errors, bool) or not isinstance(max_errors, int) or max_errors < 0
    ):
        raise ValueError("max_errors must be a non-negative integer or None")

    # Normalize schema input
    if isinstance(schema, dict):
        schema = Schema(schema)

    adapter = resolve_adapter(data)
    names = adapter.column_names()
    if len(set(names)) != len(names):
        issue = Issue(
            column="*",
            rule="unique_column_names",
            message="Duplicate column names make the schema ambiguous. Rename them first.",
        )
        return ValidationResult(
            issues=[] if max_errors == 0 else [issue],
            errors_hidden=max_errors == 0,
        )

    # A warning must never consume the last slot and mask a later error.
    # With an empty display budget look for one error and hide its details.
    limit = max(1, max_errors) if max_errors is not None else None
    issues: list[Issue] = []
    warnings: list[Issue] = []

    def _add(issue: Issue | None) -> None:
        if issue is None:
            return
        if limit is None or issue.severity == "error":
            issues.append(issue)
        elif len(warnings) < limit:
            warnings.append(issue)

    def _add_many(new_issues: list[Issue]) -> None:
        for issue in new_issues:
            _add(issue)

    def _at_limit() -> bool:
        return limit is not None and len(issues) >= limit

    # Check for extra columns in strict mode
    if schema.strict or not schema.allow_extra:
        data_columns = set(names)
        schema_columns = set(schema.column_names)
        extra = data_columns - schema_columns
        for col in sorted(extra, key=str):
            if _at_limit():
                break
            _add(Issue(
                column=str(col),
                rule="no_extra_columns",
                message=f"Column {col!r} is not defined in the schema (strict mode)",
                severity="error",
            ))

    # Validate each schema field
    for col_name, field_def in schema.fields.items():
        if _at_limit():
            break

        # 1. Column existence
        exists_issue = check_column_exists(adapter, col_name, field_def)
        if exists_issue is not None:
            _add(exists_issue)
            continue  # Can't check further if column doesn't exist

        if isinstance(adapter, PandasAdapter) and adapter.accepts_numeric(
            col_name, field_def
        ):
            continue

        # 2. Dtype compatibility
        _add(check_dtype_compatibility(adapter, col_name, field_def))
        if _at_limit():
            break

        # 3. Null constraint
        _add(check_null_constraint(adapter, col_name, field_def))
        if _at_limit():
            break

        # 4. Uniqueness
        _add(check_uniqueness(adapter, col_name, field_def))
        if _at_limit():
            break

        # 5. Allowed values (set-level check — fast)
        _add_many(check_allowed_values(adapter, col_name, field_def))
        if _at_limit():
            break

        # 6. Per-value validation (semantic, min/max, pattern)
        bucket = warnings if field_def.severity == "warning" else issues
        remaining = (limit - len(bucket)) if limit is not None else None
        if remaining != 0:
            _add_many(
                check_per_value_validation(
                    adapter, col_name, field_def, max_issues=remaining
                )
            )

    if max_errors == 0:
        return ValidationResult(issues=[], errors_hidden=bool(issues))
    if limit is not None:
        issues.extend(warnings[: limit - len(issues)])
    return ValidationResult(issues=issues)
