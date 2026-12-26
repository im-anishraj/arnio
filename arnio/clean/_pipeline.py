"""Pipeline class and ``clean()`` function."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import TYPE_CHECKING, Any

import pandas as pd

from arnio.adapt._detect import resolve_adapter
from arnio.adapt._dict import DictAdapter
from arnio.adapt._pandas import PandasAdapter
from arnio.clean._registry import _BUILTIN_STEPS, StepFn, get_step
from arnio.exceptions import PipelineError

if TYPE_CHECKING:
    from arnio.adapt._protocol import DataFrameAdapter

# Step specification types that users can pass:
#   - str:                    "strip_whitespace"
#   - tuple[str, dict]:       ("normalize_case", {"case": "lower"})
StepSpec = str | tuple[str, dict[str, Any]]


def _normalize_step(spec: StepSpec) -> tuple[str, dict[str, Any]]:
    """Normalize a step specification to (name, params)."""
    if isinstance(spec, str):
        return spec, {}
    if isinstance(spec, tuple) and len(spec) == 2:
        name, params = spec
        if isinstance(name, str) and isinstance(params, dict):
            return name, params
    raise TypeError(
        f"Step must be a string or (string, dict) tuple, got {type(spec).__name__}: {spec!r}"
    )


def _copy_step(name: str, params: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    # Custom steps may use resources that cannot be deep-copied.
    return name, deepcopy(params) if name in _BUILTIN_STEPS else params.copy()


def _mapping_from_items(items: Any) -> dict[Any, Any]:
    """Restore JSON scalar keys without silently collapsing duplicate pairs."""
    if not isinstance(items, list):
        raise ValueError("mapping_items must be a list of key-value pairs")
    mapping: dict[Any, Any] = {}
    for pair in items:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Expected a [key, value] pair in mapping_items")
        key, value = pair
        if isinstance(key, (list, dict)):
            raise ValueError("Replacement keys must be JSON scalars")
        if key in mapping:
            raise ValueError("Duplicate replacement key in mapping_items")
        mapping[key] = value
    return mapping


def _fused_case(params: dict[str, Any], following: StepSpec) -> str | None:
    """Combine only consecutive built-ins with identical, valid selections."""
    if params.keys() - {"columns"}:
        return None
    try:
        name, options = _normalize_step(following)
    except TypeError:
        return None  # Let the usual runner report the invalid step in order.
    if name != "normalize_case" or options.keys() - {"columns", "case"}:
        return None
    cols, other = params.get("columns"), options.get("columns")
    for names in (cols, other):
        if names is not None and not (
            isinstance(names, list)
            and all(isinstance(n, str) for n in names)
            and len(set(names)) == len(names)
        ):
            return None
    case = options.get("case", "lower")
    if cols == other and isinstance(case, str) and case in {"lower", "upper", "title"}:
        return case
    return None


def _proposed_names(
    step_fn: StepFn, adapter: DataFrameAdapter, params: dict[str, Any]
) -> list[str]:
    """Run a rename on an empty frame to learn the new names.

    The data keeps its flags, and pandas raises its own error for a frame that
    disallows duplicate labels. Checking first gives one error in both modes.
    """
    source = adapter._inner if isinstance(adapter, DictAdapter) else adapter
    # Reuse the index itself. A list of names would flatten a MultiIndex, and
    # pandas renames each of its levels separately.
    columns = (
        source.unwrap().columns
        if isinstance(source, PandasAdapter)
        else source.column_names()
    )
    probe = PandasAdapter(pd.DataFrame(columns=columns))
    return step_fn(probe, **params).column_names()


def _check_new_names(before: list[str], after: list[str], step: str) -> None:
    """Reject a rename that gives different columns the same name.

    Names that were already duplicated are left for the caller to resolve.
    """
    sources: dict[str, dict[str, None]] = {}
    for old, new in zip(before, after, strict=True):
        sources.setdefault(new, {})[old] = None
    clashes = [
        f"{list(old)!r} become {new!r}" for new, old in sources.items() if len(old) > 1
    ]
    if clashes:
        raise ValueError(
            f"{step!r} would create duplicate column names: {'; '.join(clashes)}. "
            "Use unique names."
        )


def clean(data: Any, steps: list[StepSpec]) -> Any:
    """Apply declarative cleaning operations and return cleaned data.

    DataFrame inputs return DataFrames. Both record lists and column-oriented
    dictionaries return a list of records.

    Args:
        data: Any supported data type.
        steps: List of step specifications. Each step is either:
            - A string: ``"strip_whitespace"``
            - A tuple: ``("normalize_case", {"case": "lower"})``

    Returns:
        A cleaned DataFrame or list of records.

    Raises:
        PipelineError: If a step fails.
        ValueError: If renaming gives different columns the same name.
    """
    adapter = resolve_adapter(data)
    adapter = adapter.working_copy()

    remaining = enumerate(steps)
    for idx, spec in remaining:
        name, params = _normalize_step(spec)
        step_fn = get_step(name)

        if name in ("rename_columns", "slugify_column_names"):
            try:
                names = adapter.column_names()
                proposed = _proposed_names(step_fn, adapter, params)
            except Exception as exc:
                raise PipelineError(name, idx, exc) from exc
            _check_new_names(names, proposed, name)

        try:
            if (
                name == "strip_whitespace"
                and isinstance(adapter, PandasAdapter)
                and isinstance(steps, (list, tuple))
                and idx + 1 < len(steps)
            ):
                case = _fused_case(params, steps[idx + 1])
                if case is not None:
                    adapter.normalize_case(
                        params.get("columns"), case=case, strip_first=True
                    )
                    next(remaining)
                    continue
            adapter = step_fn(adapter, **params)
        except Exception as exc:
            raise PipelineError(name, idx, exc) from exc

    return adapter.unwrap()


class Pipeline:
    """Reusable, serializable cleaning pipeline.

    A pipeline is a sequence of cleaning steps that can be defined once
    and applied to multiple datasets.

    Examples:
        >>> pipe = ar.Pipeline([
        ...     "strip_whitespace",
        ...     "drop_duplicates",
        ...     ("normalize_case", {"case": "lower"}),
        ... ])
        >>> cleaned_df = pipe.run(df)
        >>> pipe.to_yaml()  # Save for version control
    """

    __slots__ = ("_steps",)

    def __init__(self, steps: list[StepSpec]) -> None:
        # Validate all steps eagerly
        self._steps: list[tuple[str, dict[str, Any]]] = [
            _copy_step(*_normalize_step(s)) for s in steps
        ]

    @property
    def steps(self) -> list[tuple[str, dict[str, Any]]]:
        """Return copies of the pipeline's step definitions."""
        return [_copy_step(name, params) for name, params in self._steps]

    def run(self, data: Any) -> Any:
        """Execute the pipeline on data.

        Args:
            data: Any supported data type.

        Returns:
            A cleaned DataFrame or list of records.
        """
        # Reconstruct step specs for clean()
        step_specs: list[StepSpec] = [
            name if not params else (name, params)
            for name, params in self._steps
        ]
        return clean(data, step_specs)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the pipeline to a dict."""
        return {
            "steps": [
                {"name": name, "params": params}
                for name, params in self.steps
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Pipeline:
        """Deserialize a pipeline from a dict."""
        if not isinstance(data, dict):
            raise ValueError(f"Expected a dictionary, got {type(data).__name__}")

        steps: list[StepSpec] = []
        raw_steps = data.get("steps", [])
        if not isinstance(raw_steps, list):
            raise ValueError(f"Pipeline 'steps' must be a list, got {type(raw_steps).__name__}")

        for step_data in raw_steps:
            name = step_data["name"]
            params = step_data.get("params", {})
            if name == "replace_values" and "mapping_items" in params:
                if "mapping" in params:
                    raise ValueError("Specify only one of mapping and mapping_items")
                params = params.copy()
                params["mapping"] = _mapping_from_items(params.pop("mapping_items"))
            if params:
                steps.append((name, params))
            else:
                steps.append(name)
        return cls(steps)

    def to_json(self, *, indent: int = 2) -> str:
        """Serialize to JSON, preserving scalar replacement keys as typed pairs."""
        data = self.to_dict()
        for step in data["steps"]:
            if step["name"] != "replace_values":
                continue
            params = step["params"]
            mapping = params.get("mapping", {})
            if all(isinstance(key, str) for key in mapping):
                continue
            if any(key is not None and not isinstance(key, (str, int, float)) for key in mapping):
                raise TypeError("Replacement keys must be JSON scalars")
            # An object would turn both 1 and "1" into the same string key.
            params["mapping_items"] = list(params.pop("mapping").items())
        return json.dumps(data, indent=indent, allow_nan=False)

    @classmethod
    def from_json(cls, json_str: str) -> Pipeline:
        """Deserialize from a JSON string."""
        return cls.from_dict(json.loads(json_str))

    def to_yaml(self) -> str:
        """Serialize to a YAML string.

        Requires PyYAML (``pip install arnio[yaml]``).
        """
        try:
            import yaml
        except ImportError:
            raise ImportError(
                "PyYAML is required for YAML serialization. "
                "Install it with: pip install arnio[yaml]"
            ) from None

        return yaml.dump(self.to_dict(), default_flow_style=False, sort_keys=False)

    @classmethod
    def from_yaml(cls, yaml_str: str) -> Pipeline:
        """Deserialize from a YAML string.

        Requires PyYAML (``pip install arnio[yaml]``).
        """
        try:
            import yaml
        except ImportError:
            raise ImportError(
                "PyYAML is required for YAML deserialization. "
                "Install it with: pip install arnio[yaml]"
            ) from None

        return cls.from_dict(yaml.safe_load(yaml_str))

    def __len__(self) -> int:
        return len(self._steps)

    def __repr__(self) -> str:
        step_names = [name for name, _ in self._steps]
        return f"Pipeline({step_names})"
