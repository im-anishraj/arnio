"""pandas DataFrame accessor — ``df.arnio.*`` convenience methods.

Registered automatically when arnio is imported.
"""

from __future__ import annotations

from collections.abc import Sequence  # noqa: TC003 - Used by get_type_hints().
from typing import Any

import pandas as pd


@pd.api.extensions.register_dataframe_accessor("arnio")
class ArnioPandasAccessor:
    """Arnio methods accessible directly on any pandas DataFrame.

    Usage::

        import arnio as ar
        import pandas as pd

        df = pd.DataFrame({"email": ["a@b.com", "bad"], "age": [25, -1]})

        # Profile
        report = df.arnio.profile()

        # Validate
        result = df.arnio.validate(schema)

        # Clean
        cleaned = df.arnio.clean(["strip_whitespace", "drop_duplicates"])
    """

    def __init__(self, pandas_obj: pd.DataFrame) -> None:
        self._df = pandas_obj

    def validate(
        self,
        schema: Any,
        *,
        max_errors: int | None = None,
    ) -> Any:
        """Validate the DataFrame against a schema.

        Returns:
            A ValidationResult with all issues found.
        """
        from arnio.validate import validate
        return validate(self._df, schema, max_errors=max_errors)

    def profile(self, *, exclude_columns: Sequence[str] | None = None) -> Any:
        """Profile selected columns, comparing full rows for duplicates.

        Returns:
            A ProfileReport with quality score and column metrics.
        """
        from arnio.profile import profile
        return profile(self._df, exclude_columns=exclude_columns)

    def inspect(self, *, key: str | None = None) -> Any:
        """Rank issues and generate a local inspection report."""
        from arnio._inspect import inspect
        return inspect(self._df, key=key)

    def doctor(self, *, key: str | None = None) -> Any:
        """Diagnose data quality and estimate memory savings without editing data."""
        from arnio._doctor import doctor
        return doctor(self._df, key=key)

    def learn(self, **kwargs: Any) -> Any:
        """Learn a Guard contract from this approved DataFrame."""
        from arnio._monitor import learn
        return learn(self._df, **kwargs)

    def guard(self, contract: Any, **kwargs: Any) -> Any:
        """Check this DataFrame against a contract or local contract file."""
        from arnio._monitor import guard
        return guard(self._df, contract, **kwargs)

    def diff(self, after: pd.DataFrame, *, key: str) -> Any:
        """Compare this snapshot with a newer one by key."""
        from arnio._diff import diff
        return diff(self._df, after, key=key)

    def preview(self, steps: Any, **kwargs: Any) -> Any:
        """Preview built-in cleaning operations with optional protections."""
        from arnio.clean._preview import preview
        return preview(self._df, steps, **kwargs)

    def preview_merge(
        self, right: pd.DataFrame, *, on: str | Sequence[str], **kwargs: Any
    ) -> Any:
        """Forecast a join and optionally require matches on the left, right or both.

        Pass ``require_match="left"`` to block unmatched DataFrame rows.
        Inspect ``plan.coverage`` and ``plan.totals[name].unmatched`` before applying.
        """
        from arnio._merge import preview_merge
        return preview_merge(self._df, right, on=on, **kwargs)

    def clean(self, steps: list[Any]) -> pd.DataFrame:
        """Apply cleaning steps and return a cleaned DataFrame.

        Args:
            steps: List of step specifications.

        Returns:
            A cleaned pandas DataFrame.
        """
        from arnio.clean import clean
        return clean(self._df, steps)  # type: ignore[no-any-return]

    def suggest(
        self, *, exclude_columns: Sequence[str] | None = None
    ) -> list[dict[str, Any]]:
        """Suggest cleaning steps, comparing full rows for duplicates.

        Returns:
            A list of suggestion dicts.
        """
        from arnio.profile import suggest
        return suggest(self._df, exclude_columns=exclude_columns)

    def is_valid(self, schema: Any) -> bool:
        """Check if the DataFrame passes validation.

        Returns:
            True if no error-level issues were found.
        """
        from arnio.validate import validate
        return validate(self._df, schema).passed

    def check(self, schema: Any, **kwargs: Any) -> None:
        """Assert that the DataFrame passes validation. Raises on failure."""
        from arnio.gates import check
        check(self._df, schema, **kwargs)
