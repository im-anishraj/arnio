"""Record identity, cleaning and replay of saved plans."""

import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

import arnio as ar


@pytest.mark.parametrize("start", [2**53, -(2**53) - 1, 2**63, 2**64 - 2])
@pytest.mark.parametrize("layout", ["records", "columns"])
def test_nullable_identifiers_survive_adapter_conversion(layout, start):
    ids = [start, start + 1, None, start]
    data = {"id": ids} if layout == "columns" else [{"id": n} for n in ids]
    result = ar.clean(data, ["drop_duplicates"])
    assert len(result) == 3
    assert result[:2] == [{"id": start}, {"id": start + 1}]
    assert pd.isna(result[2]["id"])
    assert ar.profile(data).duplicate_count == 1
    with pytest.raises(ar.ValidationError):
        ar.check(data, {"id": ar.Int(max=start)}, max_errors=0)


def test_missing_record_keys_and_numpy_integers_keep_exact_values():
    n = 2**53
    data = [{"id": np.int64(n + 1)}, {}, {"id": n}]
    r = ar.validate(data, {"id": ar.Int(max=n)})
    assert [i.row_index for i in r.issues if i.severity == "error"] == [0]
    assert ar.clean(data, [("fill_nulls", {"column": "id", "value": 0})]) == [
        {"id": n + 1},
        {"id": 0},
        {"id": n},
    ]


@pytest.mark.parametrize(
    "values", [[2**53, 2**53 + 1, 1.5, None], [-1, 2**63, 2**63 + 1, None]]
)
def test_mixed_numbers_keep_exact_ids(values):
    result = ar.clean({"id": values}, ["drop_duplicates"])
    assert len(result) == len(values)
    assert [row["id"] for row in result[:-1]] == values[:-1]
    assert pd.isna(result[-1]["id"])


def test_column_dict_returns_records_and_empty_rows_keep_their_positions():
    data = {"x": [1, 2]}
    assert ar.clean(data, []) == [{"x": 1}, {"x": 2}]
    pipe = ar.Pipeline([("drop_columns", {"columns": ["x"]})])
    assert pipe.run(data) == [{}, {}]
    assert pipe.run([{"x": 1}]) == [{}]
    assert data == {"x": [1, 2]}


@pytest.mark.parametrize(
    "step",
    ["slugify_column_names", ("rename_columns", {"mapping": {"A": "a"}})],
)
def test_record_export_rejects_ambiguous_column_names(step):
    data = [{"A": 1, "a": 2}]
    with pytest.raises(ValueError, match=r"(?i)duplicate|unique"):
        ar.clean(data, [step])
    assert data == [{"A": 1, "a": 2}]


def test_cast_to_string_converts_values_and_keeps_nulls():
    frame = pd.DataFrame({"id": pd.array([1, None], dtype="Int64")})
    steps = [("cast_column", {"column": "id", "dtype": "string"})]
    result = ar.clean(frame, steps)
    assert isinstance(result["id"].dtype, pd.StringDtype)
    assert result.iat[0, 0] == "1" and pd.isna(result.iat[1, 0])
    plan = ar.preview(frame, steps)
    assert plan.steps[0].changed_positions == (0,)
    pd.testing.assert_frame_equal(plan.apply(frame, confirm=True), result)


def test_pipeline_json_preserves_typed_replacement_keys():
    mapping = {1: "number", "1": "text", 2.5: "float", False: "boolean", None: "empty"}
    p = ar.Pipeline([("replace_values", {"column": "x", "mapping": mapping})])
    restored = ar.Pipeline.from_json(p.to_json())
    assert restored.steps == p.steps
    assert list(map(type, restored.steps[0][1]["mapping"])) == list(map(type, mapping))
    data = pd.DataFrame({"x": pd.Series([1, "1", 2.5], dtype=object)})
    assert restored.run(data)["x"].tolist() == ["number", "text", "float"]
    assert p.steps[0][1]["mapping"] == mapping


def test_pipeline_json_keeps_string_keys_backwards_compatible():
    p = ar.Pipeline([("replace_values", {"column": "x", "mapping": {"1": "a"}})])
    assert json.loads(p.to_json()) == p.to_dict()
    assert ar.Pipeline.from_json(p.to_json()).steps == p.steps
    with pytest.raises(TypeError, match="key"):
        ar.Pipeline([("replace_values", {"mapping": {(1, 2): 3}})]).to_json()


@pytest.mark.parametrize(
    "params",
    [
        {"mapping_items": [[1, "a"], [1, "b"]]},
        {"mapping_items": [[1]]},
        {"mapping_items": [[[], "x"]]},
        {"mapping_items": "invalid"},
        {"mapping_items": [], "mapping": {}},
    ],
)
def test_pipeline_rejects_malformed_typed_keys(params):
    payload = {"steps": [{"name": "replace_values", "params": params}]}
    with pytest.raises(ValueError):
        ar.Pipeline.from_json(json.dumps(payload))


def test_pipeline_parameters_are_isolated_from_edits():
    mapping = {1: 2}
    pipe = ar.Pipeline([("replace_values", {"column": "x", "mapping": mapping})])
    mapping[1] = 3
    pipe.steps[0][1]["mapping"][1] = 4
    pipe.to_dict()["steps"][0]["params"]["mapping"][1] = 5
    assert pipe.run([{"x": 1}]) == [{"x": 2}]


def test_changed_zone_invalidates_an_object_timestamp_snapshot():
    value = pd.Timestamp("2026-01-01", tz="UTC")
    frame = pd.DataFrame({"t": pd.Series([value], dtype=object)})
    plan = ar.preview(frame, [])
    assert plan.apply(frame.copy()).iat[0, 0] == value
    frame.iat[0, 0] = value.tz_convert(timezone(timedelta(hours=-5)))
    assert frame.iat[0, 0] == value and frame.iat[0, 0].day == 31
    with pytest.raises(ValueError, match="changed"):
        plan.apply(frame, confirm=True)


def test_changed_fold_invalidates_an_ambiguous_wall_time():
    value = datetime(2025, 11, 2, 1, 30, tzinfo=ZoneInfo("America/New_York"))
    frame = pd.DataFrame({"t": pd.Series([value], dtype=object)})
    plan = ar.preview(frame, [])
    frame.iat[0, 0] = value.replace(fold=1)
    with pytest.raises(ValueError, match="changed"):
        plan.apply(frame, confirm=True)


def test_preview_checks_category_order_even_when_unordered():
    frame = pd.DataFrame({"x": pd.Categorical(["a", "b"])})
    plan = ar.preview(frame, [])
    pd.testing.assert_frame_equal(plan.apply(frame.copy()), frame)
    frame["x"] = frame.x.cat.reorder_categories(["b", "a"])
    with pytest.raises(ValueError, match="changed"):
        plan.apply(frame, confirm=True)


def test_preview_protects_index_metadata():
    value = pd.Timestamp("2026-01-01", tz="UTC")
    converted = value.tz_convert(timezone(timedelta(hours=-5)))
    categories = pd.CategoricalIndex(["a", "b"])
    for original, changed in [
        (pd.Index([value], dtype=object), pd.Index([converted], dtype=object)),
        (categories, categories.reorder_categories(["b", "a"])),
    ]:
        frame = pd.DataFrame({"x": 1}, index=original)
        plan = ar.preview(frame, [])
        pd.testing.assert_frame_equal(plan.apply(frame.copy()), frame)
        frame.index = changed
        with pytest.raises(ValueError, match="changed"):
            plan.apply(frame, confirm=True)
