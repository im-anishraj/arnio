"""Cross-table changes, exact join forecasts and reusable cleaning rules."""

from decimal import Decimal
from itertools import product

import pandas as pd
import pytest

import arnio as ar


def test_reassigned_order_with_same_total_and_valid_relationship():
    left = pd.DataFrame(
        {"id": ["AC7", "b2", "c3"], "amount": [8000, 5000, 2000]}, index=[3, 3, 1]
    )
    right = pd.DataFrame(
        {"id": ["AC7", "ac7", "b2", "c3"], "name": ["Asha", "Ravi", "Ira", "Dev"]}
    )
    plan = ar.preview_merge(
        left,
        right,
        on="id",
        steps=["strip", "lower"],
        protect=["amount"],
        validate="m:1",
    )
    assert plan.blocked and plan.expected_rows == 3
    assert plan.reassignments == (ar.MatchChange(2, "lower", 0, (0,), (1,)),)
    assert plan.totals["amount"].before == plan.totals["amount"].after == 15000
    assert plan.totals["amount"].reassigned == 8000
    assert "8000" in plan.report()
    for secret in ("AC7", "Asha", "Ravi"):
        assert secret not in repr(plan) + plan.report() + plan.to_json()
    with pytest.raises(ar.ProtectionError):
        plan.apply(left, right, confirm=True)
    assert left.iloc[0, 0] == "AC7"


@pytest.mark.parametrize("how", ["left", "inner", "right", "outer"])
def test_forecasts_match_pandas_including_null_keys(how):
    cases = [[], ["a"], ["a", "b"], ["a", "a", None], [None, None, "b"]]
    for a, b in product(cases, repeat=2):
        left = pd.DataFrame(
            {"id": pd.Series(a, dtype="string"), "x": list(range(1, len(a) + 1))}
        )
        right = pd.DataFrame(
            {"id": pd.Series(b, dtype="string"), "y": list(range(len(b)))}
        )
        expected = left.merge(right, how=how, on="id")
        plan = ar.preview_merge(left, right, on="id", how=how, protect=["x"])
        assert plan.expected_rows == len(expected)
        assert plan.totals["x"].after == int(expected.x.sum())
        assert plan.null_matches == a.count(None) * b.count(None)
        if not plan.blocked:
            pd.testing.assert_frame_equal(
                plan.apply(left, right, confirm=True), expected
            )


def test_large_join_does_not_allocate_payload(monkeypatch):
    data = pd.DataFrame({"id": [1] * 50000})
    monkeypatch.setattr(
        pd.DataFrame, "merge", lambda *a, **kw: pytest.fail("built join")
    )
    plan = ar.preview_merge(data, data, on="id", max_rows=1000000)
    assert plan.expected_rows == 2_500_000_000
    assert plan.many_to_many_keys == 1 and plan.blocked
    assert any("max_rows" in r for r in plan.blocked_reasons)


def test_review_gained_match_and_reject_stale_inputs():
    left = pd.DataFrame({"id": [" a", "b"], "n": [1, 2]}, index=[8, 8])
    right = pd.DataFrame({"id": ["a", "b"], "name": ["first", "second"]})
    plan = ar.preview_merge(left, right, on="id", steps=["strip"])
    assert not plan.blocked and plan.changes[0].kind == "gained"
    with pytest.raises(ValueError, match="Review"):
        plan.apply(left, right)
    out = plan.apply(left, right, confirm=True)
    assert out.name.tolist() == ["first", "second"]
    assert left.id.tolist() == [" a", "b"]
    for a, b in [(left.assign(n=[2, 2]), right), (left, right.iloc[::-1])]:
        with pytest.raises(ValueError, match="changed"):
            plan.apply(a, b, confirm=True)


def test_cardinality_and_weighted_amounts():
    left = pd.DataFrame({"id": ["a", "lost"], "v": [Decimal("0.10"), Decimal("0.30")]})
    right = pd.DataFrame({"id": ["a", "a", "extra"]})
    plan = ar.preview_merge(left, right, on="id", how="inner", protect=["v"])
    assert plan.expected_rows == len(left) and plan.expanded_rows == 1
    assert plan.unmatched_left == (1,) and plan.unmatched_right == (2,)
    assert plan.totals["v"].after == Decimal("0.20") and plan.blocked
    assert ar.preview_merge(left, right, on="id", validate="m:1").blocked
    assert not ar.preview_merge(left, right, on="id", validate="1:m").blocked


@pytest.mark.parametrize(
    "opts",
    [
        {"how": "cross"},
        {"steps": "lower"},
        {"steps": ["bad"]},
        {"validate": "many"},
        {"max_rows": -1},
        {"protect": "id"},
        {"protect": ["id"]},
    ],
)
def test_invalid_merge_options(opts):
    frame = pd.DataFrame({"id": ["a"]})
    with pytest.raises((TypeError, ValueError)):
        ar.preview_merge(frame, frame, on="id", **opts)


def test_nulls_collisions_and_lost_matches_are_blocked():
    for left, right, steps in [
        ([None], [None], []),
        (["a", "A"], ["a"], ["lower"]),
        (["A"], ["A"], ["lower"]),
    ]:
        a, b = pd.DataFrame({"k": left}), pd.DataFrame({"k": right})
        plan = ar.preview_merge(a, b, on="k", steps=steps)
        assert plan.blocked
        with pytest.raises(ar.ProtectionError):
            plan.apply(a, b, confirm=True)


def test_protections_follow_renames_and_remember_first_failure():
    data = pd.DataFrame({"id": [" A", "A"], "price": [1, 2], "name": ["NA", "OK"]})
    checks = ar.protect(
        ar.preserve_unique("id"), ar.preserve_sum("price"), ar.no_new_nulls("name")
    )
    plan = ar.preview(
        data,
        [
            ("rename_columns", {"mapping": {"price": "cost"}}),
            "strip_whitespace",
            ("replace_values", {"column": "cost", "mapping": {2: 3}}),
            ("replace_values", {"column": "cost", "mapping": {3: 2}}),
            ("standardize_missing", {"tokens": {"NA"}}),
            ("fill_nulls", {"column": "name", "value": "OK"}),
        ],
        protect=checks,
    )
    assert [(v.rule, v.step) for v in plan.violations] == [
        ("preserve_unique", 2),
        ("preserve_sum", 3),
        ("no_new_nulls", 5),
    ]
    assert plan.blocked and plan.summary()["violations"] == 3
    with pytest.raises(ar.ProtectionError):
        plan.apply(data, confirm=True)


def test_cumulative_loss_boundary_and_missing_cells():
    data = pd.DataFrame({"a": [None, 2, 3, 4], "b": [1, 1, None, 1]})
    rules = [ar.max_row_loss(0.25), ar.no_new_nulls("b")]
    steps = [("drop_nulls", {"columns": [x]}) for x in ["a", "b"]]
    assert not ar.preview(data, steps[:1], protect=rules).blocked
    result = ar.preview(data, steps, protect=rules)
    assert [(v.rule, v.step) for v in result.violations] == [("max_row_loss", 2)]


def test_sum_does_not_wrap_or_round_and_column_drop_blocks():
    data = pd.DataFrame({"a": [2**62, 2**62 + 1]})
    rules = [ar.preserve_sum("a")]
    assert not ar.preview(data, [], protect=rules).blocked
    assert ar.preview(
        data, [("drop_columns", {"columns": ["a"]})], protect=rules
    ).blocked
    assert ar.preview(
        data, [("cast_column", {"column": "a", "dtype": "float64"})], protect=rules
    ).blocked
    for bad in [-1, 1.1, True, float("nan")]:
        with pytest.raises(ValueError):
            ar.max_row_loss(bad)


def test_cross_version_dtype_and_rounding_hazards_block_before_building():
    n = 2**53
    left = pd.DataFrame({"id": pd.Series([1, 2], dtype="int64")})
    right = pd.DataFrame({"id": pd.Series([1, None], dtype="UInt64")})
    plan = ar.preview_merge(left, right, on="id")
    assert plan.blocked and "dtype" in plan.report()
    for dtype in ("object", "Int64"):
        a = pd.DataFrame({"id": pd.Series([n + 1, n + 3], dtype=dtype)})
        b = pd.DataFrame({"id": pd.Series([n + 1, n + 5], dtype=dtype)})
        plan = ar.preview_merge(a, b, on="id", how="outer")
        if dtype == "object":
            assert plan.blocked and "rounding" in plan.report()
        else:
            assert set(plan.apply(a, b, confirm=True).id) == {n + 1, n + 3, n + 5}


def test_dataframe_methods():
    left = pd.DataFrame({"id": ["a", "b"], "x": [1, 2]})
    right = pd.DataFrame({"id": ["b", "a"], "y": ["two", "one"]})
    plan = left.arnio.preview_merge(right, on="id")
    assert plan.apply(left, right).y.tolist() == ["one", "two"]
    assert left.arnio.diff(left, key="id").is_identical
    assert left.arnio.inspect(key="id").passed
    assert not left.arnio.preview([], protect=[ar.preserve_unique("id")]).blocked
