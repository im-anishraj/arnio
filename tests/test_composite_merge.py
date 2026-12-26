"""Composite join forecasts, row-level diagnostics and single-key compatibility."""

from decimal import Decimal
from itertools import product

import pandas as pd
import pytest

import arnio as ar

KEYS = ("supplier", "part")


def _frame(rows):
    return pd.DataFrame(
        {
            "supplier": pd.Series([a for a, _ in rows], dtype="Int64"),
            "part": pd.Series([b for _, b in rows], dtype="string"),
            "label": pd.Series(range(len(rows)), dtype="int64"),
        }
    )


@pytest.mark.parametrize("how", ["left", "inner", "right", "outer"])
def test_forecast_matches_pandas_with_partial_nulls_and_repeated_components(how):
    cases = [
        [],
        [(1, "01")],
        [(1, "01"), (2, "01"), (2, "1")],
        [(1, "01"), (1, "01"), (2, None)],
        [(1, None), (2, None), (2, None), (None, "01"), (None, None)],
        [(None, "1"), (1, "1"), (None, None)],
    ]
    for a, b in product(cases, repeat=2):
        left, right = _frame(a), _frame(b)
        left["cost"] = pd.Series(range(1, len(a) + 1), dtype="int64")
        expected = left.merge(right, on=list(KEYS), how=how)
        plan = ar.preview_merge(left, right, on=KEYS, how=how, protect=["cost"])
        assert plan.expected_rows == len(expected)
        assert plan.totals["cost"].after == int(expected.cost.sum())
        assert plan.unmatched_left == tuple(i for i, k in enumerate(a) if k not in b)
        assert plan.unmatched_right == tuple(i for i, k in enumerate(b) if k not in a)
        assert plan.null_matches == sum(b.count(k) for k in a if None in k)
        assert plan.expanded_rows == sum(max(0, b.count(k) - 1) for k in a)
        assert plan.many_to_many_keys == sum(
            a.count(k) > 1 and b.count(k) > 1 for k in set(a)
        )
        assert plan.blocked == bool(
            plan.null_matches
            or plan.many_to_many_keys
            or expected.cost.sum() != left.cost.sum()
        )
        if not plan.blocked:
            pd.testing.assert_frame_equal(
                plan.apply(left, right, confirm=True), expected
            )


def test_column_edits_do_not_cross_suppliers_or_mutate_inputs():
    left = pd.DataFrame(
        {"supplier": ["007", "7"], "part": [" P-01", "p-01"], "qty": [9, 2]},
        index=[9, 9],
    )
    right = pd.DataFrame(
        {"supplier": ["7", "007"], "part": ["p-01", "p-01"], "price": [20, 12]}
    )
    on = list(KEYS)
    plan = left.arnio.preview_merge(
        right,
        on=on,
        steps={"part": ["strip", "lower"]},
        validate="1:1",
        protect=["qty"],
    )
    on.clear()
    assert plan.on == KEYS and not plan.blocked
    assert plan.changes == (ar.MatchChange(2, "lower", 0, (), (1,), "part"),)
    assert plan.diagnostics()["duplicate_left"] == []
    with pytest.raises(ValueError, match="Review"):
        plan.apply(left, right)
    joined = plan.apply(left, right, confirm=True)
    assert joined.price.tolist() == [12, 20]
    assert joined.supplier.tolist() == ["007", "7"]
    assert left.part.tolist() == [" P-01", "p-01"]
    for a, b in [(left.assign(supplier="7"), right), (left, right.assign(price=1))]:
        with pytest.raises(ValueError, match="changed"):
            plan.apply(a, b, confirm=True)


def test_reassignments_at_each_step_count_money_once():
    left = pd.DataFrame({"supplier": ["A"], "part": ["X"], "cost": [Decimal("1.10")]})
    right = pd.DataFrame({"supplier": ["A", "A", "a"], "part": ["X", "x", "x"]})
    plan = ar.preview_merge(
        left,
        right,
        on=KEYS,
        steps={"part": ["lower"], "supplier": ["lower"]},
        validate="m:1",
        protect=["cost"],
    )
    assert plan.reassignments == (
        ar.MatchChange(1, "lower", 0, (0,), (1,), "part"),
        ar.MatchChange(2, "lower", 0, (1,), (2,), "supplier"),
    )
    assert plan.blocked and plan.expected_rows == 1
    assert plan.totals["cost"].reassigned == Decimal("1.10")
    assert "lower on 'part'" in plan.report()
    assert "supplier" not in plan.to_json()
    with pytest.raises(ar.ProtectionError):
        plan.apply(left, right, confirm=True)


def test_distinct_complete_keys_must_not_collapse_even_when_unmatched():
    left = _frame([(1, "A"), (1, "a")])
    right = _frame([(2, "a")])
    plan = ar.preview_merge(left, right, on=KEYS, steps={"part": ["lower"]})
    assert "combine distinct" in plan.report()
    assert plan.diagnostics()["duplicate_left"][0]["left_positions"] == (0, 1)
    assert plan.blocked


def test_three_keys_and_exact_large_integer_ids():
    n = 2**53
    left = _frame([(n + 1, "x"), (n + 2, "x"), (n + 1, "x")]).assign(line=[1, 1, 2])
    right = left.iloc[::-1].copy()
    cols = [*KEYS, "line"]
    plan = ar.preview_merge(left, right, on=cols, validate="one_to_one")
    assert plan.summary()["recommendation"] == "READY"
    pd.testing.assert_frame_equal(plan.apply(left, right), left.merge(right, on=cols))
    wrong = right.assign(supplier=right.supplier.astype("UInt64"))
    assert "dtype" in ar.preview_merge(left, wrong, on=cols).report()


def test_diagnostics_rank_expansions_and_hide_values():
    key = (1, "PRIVATE")
    left = _frame([(3, "x"), key, key, (1, None), (2, "z")])
    right = _frame([(3, "x"), key, (3, "x"), key, key, (1, None), (6, "p")])
    plan = ar.preview_merge(left, right, on=KEYS, validate="1:1")
    details = plan.diagnostics(limit=1)
    assert details["expansions"] == [
        {
            "left_positions": (1,),
            "right_positions": (1,),
            "left_count": 2,
            "right_count": 3,
            "matched_rows": 6,
            "extra_rows": 4,
        }
    ]
    assert details["many_to_many"] == details["expansions"]
    assert details["null_matches"][0]["left_positions"] == (3,)
    assert details["unmatched_left"] == (4,)
    assert details["unmatched_right"] == (6,)
    assert plan.diagnostics()["duplicate_right"][0]["right_positions"] == (1, 3, 4)
    assert "PRIVATE" not in str(details) + plan.report() + plan.to_json() + repr(plan)
    assert "Left keys must be unique" in plan.report()
    assert "Right keys must be unique" in plan.report()
    for bad in [0, -1, True, 2.5]:
        with pytest.raises(ValueError, match="limit"):
            plan.diagnostics(limit=bad)


def test_composite_preview_and_diagnostics_do_not_build_cartesian_product(monkeypatch):
    frame = pd.DataFrame({"a": [1] * 50_000, "b": [2] * 50_000})
    monkeypatch.setattr(
        pd.DataFrame, "merge", lambda *a, **kw: pytest.fail("built join")
    )
    plan = ar.preview_merge(frame, frame, on=["a", "b"], max_rows=100_000)
    assert plan.blocked and plan.expected_rows == 2_500_000_000
    assert plan.diagnostics()["expansions"][0]["extra_rows"] == 2_499_950_000


@pytest.mark.parametrize("dtype", ["int64", "Int64", "string", "object"])
def test_single_column_sequences_keep_original_path_and_diagnostics(dtype):
    left = pd.DataFrame({"id": pd.Series([1, 2], dtype=dtype)})
    right = pd.DataFrame({"id": pd.Series([1, 3, 3], dtype=dtype)})
    original = ar.preview_merge(left, right, on="id", validate="m:1")
    wrapped = ar.preview_merge(left, right, on=["id"], validate="m:1")
    assert original.on == wrapped.on == "id"
    assert original.summary() == wrapped.summary()
    assert original.blocked and not original.expanded_rows
    assert original.diagnostics()["duplicate_right"][0]["right_positions"] == (1, 2)


@pytest.mark.parametrize(
    "on,options,exc",
    [
        ([], {}, ValueError),
        (["part", "part"], {}, ValueError),
        (["part", ""], {}, ValueError),
        (["part", 1], {}, ValueError),
        ({"supplier", "part"}, {}, TypeError),
        (["part", "absent"], {}, KeyError),
        (KEYS, {"steps": ["strip"]}, ValueError),
        (KEYS, {"steps": {"part": "strip"}}, TypeError),
        (KEYS, {"steps": {"label": ["strip"]}}, ValueError),
        (KEYS, {"steps": {"part": ["bad"]}}, ValueError),
        (KEYS, {"steps": {"supplier": ["strip"]}}, ValueError),
        (KEYS, {"protect": ["part"]}, ValueError),
    ],
)
def test_invalid_composite_options(on, options, exc):
    frame = _frame([(1, "P")])
    with pytest.raises(exc):
        ar.preview_merge(frame, frame, on=on, **options)


def test_composite_validation_checks_every_column_and_suffix():
    frame = _frame([(1, "A")])
    with pytest.raises(ValueError, match="index name"):
        ar.preview_merge(frame, frame.rename_axis("part"), on=KEYS)
    with pytest.raises(ValueError, match="suffixes"):
        ar.preview_merge(frame.assign(label_x=1), frame, on=KEYS)
    with pytest.raises(ValueError, match="part"):
        ar.preview_merge(frame, frame.assign(part=1), on=KEYS)
