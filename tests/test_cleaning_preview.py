"""Dry runs must match real cleaning and trace changes back to original rows."""

from itertools import product

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

import arnio as ar


def test_key_conflict_survives_deduplication():
    df = pd.DataFrame({"id": [" AC7", "ac7", "B2", "B2"]}, index=[9, 9, 7, 7])
    original = df.copy()
    plan = ar.preview(df, ["strip_whitespace", "normalize_case", "drop_duplicates"], key="id")
    assert isinstance(plan, ar.CleaningPreview)
    assert plan.steps[0].changed_positions == (0,)
    assert plan.steps[1].changed_positions == (0, 2, 3)
    assert plan.steps[1].new_duplicates == (1,)
    assert plan.removed_positions == (1, 3)
    assert plan.collisions == (ar.Collision(2, "normalize_case", (0, 1)),)
    assert "Cell edits: 4" in plan.report()
    assert "Rows remaining: 2" in plan.report()
    assert "New duplicate rows: 1" in plan.report()
    assert "Recommendation: BLOCKED" in plan.report()
    assert "AC7" not in plan.report() + repr(plan)
    for confirm in (True, False):
        with pytest.raises(ar.KeyConflict):
            plan.apply(df, confirm=confirm)
    assert_frame_equal(df, original)


def test_key_conflicts_do_not_require_equal_rows():
    frame = pd.DataFrame({"id": [" a ", "a"], "balance": [5, 17]})
    plan = ar.preview(frame, ["strip_whitespace"], key="id")
    assert plan.blocked
    assert plan.steps[0].new_duplicates == ()
    assert plan.removed_positions == ()


def test_optional_key_and_explicit_row_loss():
    frame = pd.DataFrame({"id": ["x", " x ", "y"]}, index=["a", "a", "b"])
    steps = ["strip_whitespace", "drop_duplicates"]
    before = frame.copy()
    plan = ar.preview(frame, steps)
    assert not plan.blocked
    assert plan.requires_review
    assert "Key collision events: not checked" in plan.report()
    assert plan.steps[0].new_duplicates == (1,)
    assert plan.removed_positions == (1,)
    with pytest.raises(ValueError, match="confirm"):
        plan.apply(frame)
    expected = ar.clean(frame, steps)
    result = plan.apply(frame, confirm=True)
    assert_frame_equal(result, expected)
    result.iloc[0, 0] = "changed"
    assert_frame_equal(plan.apply(frame, confirm=True), expected)
    assert_frame_equal(frame, before)


def test_rows_survive_multiple_index_resets_and_key_rename():
    frame = pd.DataFrame(
        {"ID": ["z", "Q", "Q", " q ", "p"], "n": [None, 2, 2, 3, 4]},
        index=["a", "a", "a", "a", "a"],
    )
    pipe = ar.Pipeline(["drop_nulls", "drop_duplicates", "slugify_column_names",
                        "strip_whitespace", "normalize_case"])
    plan = ar.preview(frame, pipe, key="ID")
    assert plan.steps[0].removed_positions == (0,)
    assert plan.steps[1].removed_positions == (2,)
    assert plan.steps[2].renamed_columns == (("ID", "id"),)
    assert plan.steps[3].changed_positions == (3,)
    assert plan.collisions == (ar.Collision(5, "normalize_case", (1, 3)),)


@pytest.mark.parametrize("how", ["any", "all"])
@pytest.mark.parametrize("columns", [None, ["a"], ["a", "b"], []])
def test_null_filter_agrees_with_pandas(how, columns):
    frame = pd.DataFrame({"a": [None, 1, 2, None], "b": [3, None, 4, None]})
    steps = [("drop_nulls", {"columns": columns, "how": how})]
    plan = ar.preview(frame, steps)
    kept = frame.dropna(subset=columns, how=how).index
    assert plan.removed_positions == tuple(i for i in range(len(frame)) if i not in kept)
    assert_frame_equal(plan.apply(frame, confirm=True), ar.clean(frame, steps))


def test_column_removal_creates_duplicate_and_dtype_change():
    df = pd.DataFrame({"a": ["1", "1"], "b": [1, 2]})
    steps = [
        ("rename_columns", {"mapping": {"a": "text"}}),
        ("cast_column", {"column": "text", "dtype": "int64"}),
        ("drop_columns", {"columns": ["b"]}),
    ]
    plan = ar.preview(df, steps)
    assert plan.steps[0].renamed_columns == (("a", "text"),)
    assert plan.steps[1].dtype_changes == ("text",)
    assert plan.steps[2].removed_columns == ("b",)
    assert plan.steps[2].new_duplicates == (1,)
    assert_frame_equal(plan.apply(df, confirm=True), ar.clean(df, steps))


def test_missing_tokens_and_replacements():
    df = pd.DataFrame({"x": pd.Series(["?", None, "a", pd.NA], dtype="object")})
    steps = [
        ("standardize_missing", {"tokens": {"?"}}),
        ("fill_nulls", {"column": "x", "value": "missing"}),
        ("replace_values", {"column": "x", "mapping": {"a": "z"}}),
    ]
    plan = ar.preview(df, steps)
    assert plan.steps[0].changed_positions == (0,)
    assert plan.steps[1].changed_positions == (0, 1, 3)
    assert plan.steps[2].changed_positions == (2,)
    assert_frame_equal(plan.apply(df, confirm=True), ar.clean(df, steps))


def test_no_custom_step_is_executed():
    calls = []

    def record(adapter):
        calls.append(adapter)
        return adapter

    ar.register_step("record_test", record)
    try:
        with pytest.raises(ValueError, match="built-in"):
            ar.preview(pd.DataFrame({"x": [1]}), ["record_test"])
        assert calls == []
    finally:
        ar.unregister_step("record_test")


@pytest.mark.parametrize("mutation", ["values", "index", "dtype", "name", "types"])
def test_stale_input_fails_even_with_confirmation(mutation):
    df = pd.DataFrame({"a": pd.Series([1, 2], dtype="object")})
    plan = ar.preview(df, [])
    if mutation == "values":
        df.iloc[0, 0] = 10
    elif mutation == "index":
        df.index = [3, 4]
    elif mutation == "dtype":
        df["a"] = df.a.astype("int64")
    elif mutation == "name":
        df.index.name = "modified"
    else:
        df.iloc[0, 0] = True
    with pytest.raises(ValueError, match="changed"):
        plan.apply(df, confirm=True)


def test_empty_frame_nullable_values_and_noop():
    df = pd.DataFrame({"id": pd.Series([], dtype="string")})
    assert_frame_equal(ar.preview(df, ["drop_duplicates"]).apply(df), df)
    frame = pd.DataFrame({"a": pd.Series(["x", pd.NA, "y"], dtype="string")})
    plan = ar.preview(frame, ["strip_whitespace"])
    assert "Recommendation: READY" in plan.report()
    assert_frame_equal(plan.apply(frame), frame)
    assert plan.steps[0].cell_edits == 0
    dropped = ar.preview(frame, [("drop_columns", {"columns": ["a"]})])
    assert dropped.apply(frame, confirm=True).shape == (3, 0)


def test_invalid_schema_and_parameters():
    with pytest.raises(TypeError):
        ar.preview({"a": [1]}, [])
    with pytest.raises(TypeError, match="scalar"):
        ar.preview(pd.DataFrame({"x": [[1]]}), [])
    with pytest.raises(TypeError):
        ar.preview(pd.DataFrame({"x": ["a"]}), "drop_duplicates")
    frame = pd.DataFrame({"id": ["a"], "n": [1]})
    with pytest.raises(ValueError, match="unique"):
        ar.preview(frame, [("rename_columns", {"mapping": {"id": "n"}})])
    with pytest.raises(ValueError, match="protected key"):
        ar.preview(frame, [("drop_columns", {"columns": ["id"]})], key="id")
    with pytest.raises(KeyError):
        ar.preview(frame, [], key="other")
    with pytest.raises(ValueError, match="nonblank"):
        ar.preview(frame, [], key="n")
    with pytest.raises(ar.PipelineError) as exc:
        ar.preview(frame, ["strip_whitespace", ("normalize_case", {"case": "bad"})])
    assert exc.value.step_index == 1


def test_all_short_text_inputs_match_reference_and_original_positions():
    for values in product(["A", "a", " a "], repeat=3):
        df = pd.DataFrame({"id": list(values)}, index=[1, 1, 2])
        steps = ["strip_whitespace", "normalize_case", "drop_duplicates"]
        plan = ar.preview(df, steps, key="id")
        expected = any(
            a != b and a.strip().lower() == b.strip().lower()
            for a, b in product(values, repeat=2)
        )
        assert plan.blocked == expected
        assert plan.removed_positions == (1, 2)
        plain = ar.preview(df, steps)
        assert_frame_equal(plain.apply(df, confirm=True), ar.clean(df, steps))


def test_non_key_edits_and_already_equal_keys_do_not_block():
    df = pd.DataFrame({"code": ["a", "a", "b"], "note": [" X ", "y", "z"]})
    steps = [("strip_whitespace", {"columns": ["note"]})]
    plan = ar.preview(df, steps, key="code")
    assert not plan.blocked
    assert plan.steps[0].cell_edits == 1
    assert_frame_equal(plan.apply(df), ar.clean(df, steps))


def test_collisions_after_rename_and_replacement():
    df = pd.DataFrame({"old": ["x", "x", "y"], "order": [1, 2, 3]})
    steps = [
        ("rename_columns", {"mapping": {"old": "new"}}),
        ("replace_values", {"column": "new", "mapping": {"y": "x"}}),
    ]
    plan = ar.preview(df, steps, key="old")
    assert plan.collisions == (ar.Collision(2, "replace_values", (0, 1, 2)),)
    assert plan.steps[1].new_duplicates == ()


def test_mixed_object_column_and_duplicate_index():
    df = pd.DataFrame({"x": pd.Series([" x ", 7, pd.NA, None], dtype=object)})
    df.index = ["z", "z", "b", "b"]
    plan = ar.preview(df, ["strip_whitespace"])
    assert plan.steps[0].changed_positions == (0,)
    assert plan.steps[0].cell_edits == 1
    assert_frame_equal(plan.apply(df), ar.clean(df, ["strip_whitespace"]))


def test_chained_row_deletions_trace_positions_in_source_order():
    df = pd.DataFrame({"v": [None, "a", "a", "b", "b", None]})
    steps = ["drop_duplicates", "drop_nulls"]
    plan = ar.preview(df, steps)
    assert plan.steps[0].removed_positions == (2, 4, 5)
    assert plan.steps[1].removed_positions == (0,)
    assert plan.removed_positions == (0, 2, 4, 5)
    assert_frame_equal(plan.apply(df, confirm=True), ar.clean(df, steps))
