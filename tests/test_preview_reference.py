"""Reference tests for position tracking and review decisions on messy data."""

import json
from random import Random

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

import arnio as ar


@pytest.mark.parametrize("operation", ["drop_duplicates", "drop_nulls"])
def test_filter_that_only_resets_an_index_still_requires_review(operation):
    orders = pd.DataFrame({"amount": [15, 20]}, index=pd.Index(["T9", "T1"], name="order"))
    plan = ar.preview(orders, [operation])
    assert plan.removed_positions == ()
    assert plan.steps[0].index_reset
    assert plan.summary()["index_resets"] == 1
    assert plan.requires_review
    with pytest.raises(ValueError, match="confirm"):
        plan.apply(orders)
    assert_frame_equal(plan.apply(orders, confirm=True), ar.clean(orders, [operation]))
    plain = orders.reset_index(drop=True)
    assert not ar.preview(plain, [operation]).requires_review


def test_missing_token_review_has_safe_machine_readable_counts():
    frame = pd.DataFrame(
        {"secret_key": ["A17", "B19", "C23"], "customer": ["?", "?", None],
         "town": ["?", "Boise", None]},
        index=["sensitive", "sensitive", "internal"],
    )
    plan = ar.preview(frame, [("standardize_missing", {"tokens": {"?"}})], key="secret_key")
    assert plan.steps[0].new_missing_positions == (0, 1)
    assert plan.steps[0].cell_edits == 3
    counts = plan.summary()
    assert counts["rows_with_new_nulls"] == 2
    assert counts["recommendation"] == "REVIEW"
    assert counts["collision_events"] == 0
    assert ar.preview(frame, []).summary()["collision_events"] is None
    assert not any(v in json.dumps(counts) + plan.report() for v in (
        "A17", "B19", "sensitive", "secret_key", "Boise", "customer"
    ))
    with pytest.raises(ValueError, match="confirm"):
        plan.apply(frame)


@pytest.mark.parametrize("dtype", ["object", "string"])
def test_blank_and_missing_cells_are_distinct_from_equal_nulls(dtype):
    df = pd.DataFrame({"value": pd.Series(["bad", None, "okay", "bad"], dtype=dtype)})
    df.index = [7, 7, 7, 7]
    plan = ar.preview(df, [
        ("standardize_missing", {"tokens": {"bad"}}),
        ("drop_nulls", {"columns": ["value"]}),
    ])
    assert plan.steps[0].changed_positions == (0, 3)
    assert plan.steps[0].new_missing_positions == (0, 3)
    assert plan.removed_positions == (0, 1, 3)
    assert plan.apply(df, confirm=True)["value"].tolist() == ["okay"]


def test_index_and_nullable_dtypes_through_filter_and_collision():
    df = pd.DataFrame({
        "id": pd.Series(["x", "Z11", "Z11", " z11 ", "0001"], dtype="string"),
        "amount": pd.Series([pd.NA, 2, 2, 2, 1], dtype="Int64"),
    })
    df.index = pd.MultiIndex.from_tuples([("s", 1)] * 5)
    plan = ar.preview(df, [
        "drop_nulls", "strip_whitespace", "normalize_case", "drop_duplicates",
    ], key="id")
    assert plan.collisions == (ar.Collision(3, "normalize_case", (1, 2, 3)),)
    assert plan.steps[2].new_duplicates == (3,)
    assert plan.removed_positions == (0, 2, 3)
    assert plan.summary()["recommendation"] == "BLOCKED"


def test_readonly_report_survives_a_mutated_summary_copy():
    frame = pd.DataFrame({"id": [" KA", "ka"]})
    plan = ar.preview(frame, ["strip_whitespace", "normalize_case"], key="id")
    counts = plan.summary()
    counts["recommendation"] = "READY"
    assert plan.summary()["recommendation"] == "BLOCKED"
    with pytest.raises(ar.KeyConflict):
        plan.apply(frame, confirm=True)


@pytest.mark.parametrize("seed", range(12))
def test_messy_order_batches_against_independent_row_model(seed):
    """The oracle operates on Python records and never calls pandas cleaning APIs."""
    random = Random(seed)
    rows = [
        (i, random.choice([" AC7", "ac7", "B2", " b2 ", "001", "1", "ß", "Σ"]),
         random.choice([None, 0, 8, 13]))
        for i in range(48)
    ]
    frame = pd.DataFrame([(key, amount) for _, key, amount in rows], columns=["id", "amount"])
    frame.index = [i % 4 for i in range(len(rows))]
    original = frame.copy()
    steps = ["drop_nulls", "strip_whitespace", "normalize_case", "drop_duplicates"]
    random.shuffle(steps)
    plan = ar.preview(frame, steps, key="id")
    collisions = []
    for number, (operation, step) in enumerate(zip(steps, plan.steps, strict=True), 1):
        prior = rows
        old = {}
        for i, key, amount in prior:
            old.setdefault((key, amount), i)
        if operation == "drop_nulls":
            rows = [r for r in prior if r[2] is not None]
        elif operation == "drop_duplicates":
            rows = [r for r in prior if old[r[1:]] == r[0]]
        else:
            edit = str.strip if operation == "strip_whitespace" else str.lower
            rows = [(i, edit(key), amount) for i, key, amount in prior]
            groups = {}
            for i, key, _ in prior:
                groups.setdefault(edit(key), []).append((i, key))
            for group in groups.values():
                if len({v for _, v in group}) > 1:
                    collisions.append(ar.Collision(number, operation, tuple(i for i, _ in group)))
        kept = {i for i, _, _ in rows}
        changed = {i: key for i, key, _ in prior}
        assert step.removed_positions == tuple(i for i, _, _ in prior if i not in kept)
        assert step.changed_positions == tuple(i for i, key, _ in rows if key != changed[i])
        seen = {}
        for i, key, amount in rows:
            seen.setdefault((key, amount), i)
        new_dups = tuple(i for i, key, amount in rows if seen[key, amount] != i and i in old.values())
        assert step.new_duplicates == new_dups
    assert plan.collisions == tuple(collisions)
    assert plan.summary()["rows_out"] == len(rows)
    assert_frame_equal(original, frame)
    plain = ar.preview(frame, steps)
    expected = pd.DataFrame([(key, amount) for _, key, amount in rows], columns=["id", "amount"])
    assert_frame_equal(plain.apply(frame, confirm=True), expected, check_dtype=False)


def test_existing_missing_values_are_never_edits_in_inferred_columns():
    df = pd.DataFrame({"x": [" ABC ", None, "xyz", None]})
    plan = ar.preview(df, ["strip_whitespace", "normalize_case"])
    assert [s.changed_positions for s in plan.steps] == [(0,), (0,)]
    assert plan.summary()["rows_with_new_nulls"] == 0
    assert plan.summary()["cell_edits"] == 2


def test_selective_null_filter_on_wide_frame_matches_pandas():
    """Missing values outside the requested column must not discard a record."""
    df = pd.DataFrame(
        {f"m{j}": pd.array([None, j, j + 1, None], dtype="Int64") for j in range(30)}
    )
    df["id"] = pd.array([" a ", "b", "c ", " d "], dtype="string")
    df["required"] = pd.array([1, None, 3, 4], dtype="Int64")
    df.index = [8, 8, 5, 5]
    original = df.copy(deep=True)
    steps = [
        ("strip_whitespace", {"columns": ["id"]}),
        ("fill_nulls", {"column": "m1", "value": -1}),
        ("drop_nulls", {"columns": ["required"]}),
    ]
    plan = ar.preview(df, steps, key="id")
    assert plan.steps[0].changed_positions == (0, 2, 3)
    assert plan.steps[1].changed_positions == (0, 3)
    assert plan.removed_positions == (1,)
    assert plan.summary()["recommendation"] == "REVIEW"
    with pytest.raises(ValueError, match="confirm"):
        plan.apply(df)

    expected = original.iloc[[0, 2, 3]].reset_index(drop=True)
    expected["id"] = pd.array(["a", "c", "d"], dtype="string")
    expected["m1"] = pd.array([-1, 2, -1], dtype="Int64")
    assert_frame_equal(plan.apply(df, confirm=True), expected)
    assert_frame_equal(ar.clean(df, steps), expected)
    assert_frame_equal(df, original)
