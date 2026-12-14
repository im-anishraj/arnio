"""Portable, versioned Guard policies and aggregate reference statistics."""

from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Literal

from arnio._diagnostics import _IDENTIFIER


def _is_id(name: str) -> bool:
    return bool(_IDENTIFIER.search(name.strip().lower()))


def _finite(value: Any) -> bool:
    return (
        type(value) in (int, float)
        and -sys.float_info.max <= value <= sys.float_info.max
    )


@dataclass(frozen=True)
class DriftConfig:
    """Fractional limits. None disables a metric. Equality is within the limit."""

    max_row_change: float | None = 0.5
    max_null_increase: float | None = 0.05
    max_mean_change: float | None = 0.2
    max_distribution_shift: float | None = 0.2
    severity: Literal["warning", "error"] = "warning"

    def __post_init__(self) -> None:
        if self.severity not in ("warning", "error"):
            raise ValueError("Drift severity must be warning or error")
        for name, value in asdict(self).items():
            if name == "severity" or value is None:
                continue
            if not _finite(value) or value < 0:
                raise ValueError(
                    f"{name} must be a finite nonnegative fraction or null"
                )
            if name in ("max_null_increase", "max_distribution_shift") and value > 1:
                raise ValueError(f"{name} cannot exceed 1")


@dataclass(frozen=True)
class _Column:
    name: str
    kind: str
    missing: int
    mean: float | None = None
    # Numeric cuts or SHA-256 digests of low-cardinality labels.
    bins: tuple[Any, ...] = ()
    counts: tuple[int, ...] = ()

    def validate(self, rows: int) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Contract columns need nonblank names")
        if self.kind not in (
            "text",
            "numeric_text",
            "integer",
            "number",
            "boolean",
            "datetime",
            "date",
            "timedelta",
            "empty",
        ):
            raise ValueError(f"Invalid kind for {self.name!r}")
        if type(self.missing) is not int or not 0 <= self.missing <= rows:
            raise ValueError("Invalid missing count")
        if (self.kind == "empty") != (self.missing == rows):
            raise ValueError("Invalid empty reference column")
        if not isinstance(self.bins, tuple) or not isinstance(self.counts, tuple):
            raise ValueError("Expected tuples of bins and counts")
        if self.mean is not None:
            if (
                not _finite(self.mean)
                or self.kind not in ("integer", "number", "numeric_text")
                or not 1 <= len(self.bins) <= 5
                or not all(_finite(x) for x in self.bins)
                or self.bins != tuple(sorted(set(self.bins)))
                or len(self.counts) != len(self.bins) + 2
            ):
                raise ValueError("Invalid numeric reference distribution")
        elif self.bins:
            if (
                self.kind not in ("text", "boolean")
                or len(self.bins) > 64
                or not all(
                    isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x)
                    for x in self.bins
                )
                or len(set(self.bins)) != len(self.bins)
                or len(self.counts) != len(self.bins) + 1
            ):
                raise ValueError("Invalid categorical reference distribution")
        elif self.counts:
            raise ValueError("Missing distribution bins")
        if self.bins and (
            not all(type(n) is int and n >= 0 for n in self.counts)
            or not sum(self.counts)
            or sum(self.counts) != rows - self.missing
        ):
            raise ValueError("Invalid reference distribution counts")
        if self.bins:
            start = 1 if self.mean is not None else 0
            if (
                any(self.counts[:start])
                or self.counts[-1]
                or not all(self.counts[start:-1])
            ):
                raise ValueError("Reference counts must match the learned buckets")


@dataclass(frozen=True)
class DataContract:
    """An explicit policy and fixed reference profile. No source rows are retained."""

    rows: int
    columns: tuple[_Column, ...]
    key: str | None = None
    immutable: tuple[str, ...] = ()
    impact: str | None = None
    allow_extra: bool = True
    allow_removals: bool = False
    drift: DriftConfig = DriftConfig()

    def __post_init__(self) -> None:
        if type(self.rows) is not int or not 1 <= self.rows <= sys.maxsize:
            raise ValueError("A contract requires a positive reference row count")
        if type(self.allow_extra) is not bool or type(self.allow_removals) is not bool:
            raise ValueError("allow_extra and allow_removals must be booleans")
        if not isinstance(self.drift, DriftConfig):
            raise TypeError("Expected a DriftConfig")
        if not isinstance(self.columns, tuple) or not self.columns:
            raise ValueError("A contract must include columns")
        for col in self.columns:
            if not isinstance(col, _Column):
                raise ValueError("Invalid contract column")
            col.validate(self.rows)
            identifier = col.name == self.key or _is_id(col.name)
            if identifier and (col.bins or col.kind == "numeric_text"):
                raise ValueError("Identifier columns cannot have a distribution")
            if (
                not identifier
                and col.kind in ("integer", "number", "numeric_text")
                and col.mean is None
            ):
                raise ValueError("Missing numeric reference statistics")
        by_name = {c.name: c for c in self.columns}
        if len(by_name) != len(self.columns):
            raise ValueError("Duplicate contract column")
        if self.key is not None:
            if not isinstance(self.key, str) or self.key not in by_name:
                raise ValueError("Unknown key column")
            col = by_name[self.key]
            if col.missing or col.kind not in ("text", "integer") or col.bins:
                raise ValueError("Expected a complete text or integer key")
        if (
            not isinstance(self.immutable, tuple)
            or not all(
                isinstance(name, str) and name in by_name and name != self.key
                for name in self.immutable
            )
            or len(set(self.immutable)) != len(self.immutable)
        ):
            raise ValueError("Choose distinct, existing non-key immutable columns")
        if self.immutable and self.key is None:
            raise ValueError("Immutable columns require a key")
        if self.impact is not None and (
            not self.immutable
            or not isinstance(self.impact, str)
            or self.impact not in by_name
            or self.impact == self.key
            or by_name[self.impact].kind not in ("integer", "number", "numeric_text")
            or by_name[self.impact].missing
        ):
            raise ValueError(
                "Impact requires immutable columns and a complete numeric amount column"
            )

    def to_dict(self) -> dict[str, Any]:
        """Return a detached, editable representation with a schema version."""
        return {
            "version": 1,
            "rows": self.rows,
            "key": self.key,
            "immutable": list(self.immutable),
            "impact": self.impact,
            "allow_extra": self.allow_extra,
            "allow_removals": self.allow_removals,
            "drift": asdict(self.drift),
            "columns": [
                dict(asdict(c), bins=list(c.bins), counts=list(c.counts))
                for c in self.columns
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DataContract:
        """Reject unknown keys and incomplete policies instead of silently weakening checks."""

        def checked(
            value: Any, model: type, extra: tuple[str, ...] = ()
        ) -> dict[str, Any]:
            if not isinstance(value, dict) or set(value) != {
                f.name for f in fields(model)
            } | set(extra):
                raise ValueError(f"Invalid or missing fields in {model.__name__}")
            return dict(value)

        obj = checked(data, cls, ("version",))
        if type(obj["version"]) is not int or obj.pop("version") != 1:
            raise ValueError("Unsupported contract version")
        obj["drift"] = DriftConfig(**checked(obj["drift"], DriftConfig))
        if not isinstance(obj["columns"], list) or not isinstance(
            obj["immutable"], list
        ):
            raise ValueError("Expected lists for columns and immutable")
        obj["immutable"] = tuple(obj["immutable"])
        columns = []
        for item in obj["columns"]:
            col = checked(item, _Column)
            for attr in ("bins", "counts"):
                if not isinstance(col[attr], list):
                    raise ValueError(f"Expected a list for {attr}")
                col[attr] = tuple(col[attr])
            columns.append(_Column(**col))
        obj["columns"] = tuple(columns)
        return cls(**obj)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, allow_nan=False)

    @classmethod
    def from_json(cls, text: str) -> DataContract:
        return cls.from_dict(json.loads(text, object_pairs_hook=_unique))

    def save(self, path: str | Path) -> None:
        """Create a new .json, .yaml or .yml file. Never overwrite a baseline."""
        target = Path(path)
        if _yaml_path(target):
            import yaml

            text = yaml.safe_dump(self.to_dict(), sort_keys=False, allow_unicode=True)
        else:
            text = self.to_json() + "\n"
        with target.open("x", encoding="utf-8") as out:
            out.write(text)

    @classmethod
    def load(cls, path: str | Path) -> DataContract:
        return load_contract(path)


def _unique(pairs: list[tuple[Any, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for k, v in pairs:
        if not isinstance(k, str) or k in result:
            raise ValueError("Contract fields must be unique string names")
        result[k] = v
    return result


def _yaml_path(path: Path) -> bool:
    if path.suffix.lower() == ".json":
        return False
    if path.suffix.lower() not in (".yaml", ".yml"):
        raise ValueError("Use a .json, .yaml or .yml contract")
    try:
        import yaml  # noqa: F401
    except ImportError:
        raise ImportError(
            "Install arnio[yaml] for YAML contracts or use .json"
        ) from None
    return True


def load_contract(path: str | Path) -> DataContract:
    """Read a local contract. Duplicate keys are invalid in either format."""
    source = Path(path)
    use_yaml = _yaml_path(source)
    text = source.read_text(encoding="utf-8-sig")
    if not use_yaml:
        return DataContract.from_json(text)
    import yaml

    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node: Any, deep: bool = False) -> dict[Any, Any]:
            return _unique(self.construct_pairs(node, deep=deep))

    try:
        loader = Loader(text)
        try:
            return DataContract.from_dict(loader.get_single_data())
        finally:
            loader.dispose()
    except yaml.YAMLError:
        raise ValueError("Invalid YAML contract") from None
