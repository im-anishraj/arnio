"""Required matches, per-input coverage and protected unmatched totals."""

import json
from decimal import Decimal

import pandas as pd
import pytest

import arnio as ar


def test_missing_catalog_row_with_unchanged_quantity_and_row_count():
    size = 10_000
    keys = ["supplier_id", "part_id"]
    orders = pd.DataFrame(
        {
            "supplier_id": ["007", "7"] * (size // 2),
            "part_id": [f"P-{i // 2:05d}" for i in range(size)],
            "qty": [1 + i % 5 for i in range(size)],
        }
    )
    catalog = orders[keys].assign(price=[11 + i % 41 for i in range(size)])
    incomplete = catalog.drop(index=100)
    options = dict(on=keys, validate="m:1", protect=["qty"], max_rows=size)
    default = ar.preview_merge(orders, incomplete, **options)
    assert default.summary()["recommendation"] == "REVIEW"
    assert default.require_match is None
    with pytest.raises(ValueError, match="Review"):
        default.apply(orders, incomplete)
    joined = default.apply(orders, incomplete, confirm=True)
    assert len(joined) == size and joined.qty.sum() == orders.qty.sum()
    assert (orders.qty * catalog.price).sum() - (joined.qty * joined.price).sum() == 29

    strict = orders.arnio.preview_merge(incomplete, require_match="left", **options)
    assert strict.require_match == "left"
    assert strict.summary()["recommendation"] == "BLOCKED"
    assert strict.unmatched_left == (100,)
    assert strict.coverage["left"] == {
        "total": 10000,
        "matched": 9999,
        "unmatched": 1,
        "rate": 0.9999,
    }
    assert strict.coverage["right"]["rate"] == 1
    assert "9,999/10,000 (99.99%)" in strict.report()
    assert strict.totals["qty"].unmatched == 1
    assert set(strict.totals) == {"qty"}
    with pytest.raises(ar.ProtectionError, match="Every left row"):
        strict.apply(orders, incomplete, confirm=True)

    repaired = ar.preview_merge(orders, catalog, require_match="both", **options)
    assert repaired.summary()["recommendation"] == "READY"
    assert repaired.totals["qty"].unmatched == 0
    pd.testing.assert_frame_equal(
        repaired.apply(orders, catalog), orders.merge(catalog, on=keys, how="left")
    )


@pytest.mark.parametrize("how", ["left", "right", "inner", "outer"])
@pytest.mark.parametrize("requirement", [None, "left", "right", "both"])
def test_requirements_are_independent_of_output_and_validate(how, requirement):
    for a, b in [([1, 2], [1]), ([1], [1, 3]), ([1, 2], [1, 3]), ([1], [1])]:
        left, right = pd.DataFrame({"id": a}), pd.DataFrame({"id": b})
        p = ar.preview_merge(
            left, right, on="id", how=how, validate="1:1", require_match=requirement
        )
        need_left = requirement in ("left", "both") and 2 in a
        need_right = requirement in ("right", "both") and 3 in b
        assert ("Every left row" in p.report()) == need_left
        assert ("Every right row" in p.report()) == need_right
        assert p.blocked == (need_left or need_right)
        assert p.coverage["left"]["rate"] == 1 / len(a)
        assert p.coverage["right"]["rate"] == 1 / len(b)
        expected = left.merge(right, on="id", how=how)
        assert p.expected_rows == len(expected)
        if p.blocked:
            with pytest.raises(ar.ProtectionError):
                p.apply(left, right, confirm=True)
        else:
            pd.testing.assert_frame_equal(p.apply(left, right, confirm=True), expected)


@pytest.mark.parametrize("a,b", [([], []), ([1], []), ([], [2])])
def test_empty_input_has_undefined_coverage_and_no_required_rows(a, b):
    left = pd.DataFrame(
        {"id": pd.Series(a, dtype="Int64"), "units": pd.Series(a, dtype="Int64")}
    )
    right = pd.DataFrame({"id": pd.Series(b, dtype="Int64")})
    plan = ar.preview_merge(
        left, right, on="id", require_match="both", protect=["units"]
    )
    assert plan.blocked == bool(a or b)
    assert plan.totals["units"].unmatched == sum(a)
    for side, rows in [("left", a), ("right", b)]:
        assert plan.coverage[side]["rate"] == (0.0 if rows else None)
    assert "0/0 (N/A)" in plan.report()
    assert json.loads(plan.to_json(include_coverage=True))["coverage"] == plan.coverage


@pytest.mark.parametrize("how", ["left", "inner", "right", "outer"])
def test_totals_count_unmatched_source_rows_once_even_with_duplicate_indexes(how):
    left = pd.DataFrame(
        {
            "id": ["found", "absent", "absent", "other", "unknown"],
            "amount": [
                Decimal("1.25"),
                Decimal("9.75"),
                Decimal("-1.00"),
                Decimal("0.25"),
                None,
            ],
            "units": pd.Series([1, 2, 3, 4, None], dtype="Int64"),
        }
    )
    left.index = [41] * len(left)
    right = pd.DataFrame({"id": ["found", "found", "unused"]})
    p = ar.preview_merge(left, right, on="id", how=how, protect=["amount", "units"])
    assert p.expanded_rows == 1
    assert p.coverage["left"] == {"total": 5, "matched": 1, "unmatched": 4, "rate": 0.2}
    assert p.coverage["right"]["matched"] == 2
    assert p.coverage["right"]["rate"] == 2 / 3
    assert p.totals["amount"].unmatched == Decimal("9.00")
    assert p.totals["amount"].after == (
        Decimal("11.50") if how in ("left", "outer") else Decimal("2.50")
    )
    assert p.totals["units"].unmatched == 9
    assert "Unmatched left total for 'amount': 9.00" in p.report()
    assert p.diagnostics(limit=1)["coverage"] == p.coverage


def test_unmatched_amount_survives_offsetting_expansion_and_loss():
    left = pd.DataFrame({"id": [1, 2], "value": [42, 42]})
    right = pd.DataFrame({"id": [1, 1]})
    plan = ar.preview_merge(left, right, on="id", how="inner", protect=["value"])
    total = plan.totals["value"]
    assert total.before == total.after == 84
    assert plan.expected_rows == 2 and not plan.blocked
    assert total.unmatched == 42
    assert plan.coverage["left"]["rate"] == 0.5
    assert plan.coverage["right"]["rate"] == 1


def test_coverage_and_impact_follow_final_keys_after_edits():
    left = pd.DataFrame({"s": [1, 1, 2], "id": [" x ", "Y", "Z"], "qty": [11, 12, 13]})
    right = pd.DataFrame({"s": [1, 1, 2, 2], "id": ["x", "Y", "Z", "z"]})
    plan = ar.preview_merge(
        left,
        right,
        on=["s", "id"],
        steps={"id": ["strip", "lower"]},
        protect=["qty"],
        require_match="both",
    )
    assert [c.kind for c in plan.changes] == ["gained", "lost", "reassigned"]
    assert plan.unmatched_left == (1,) and plan.unmatched_right == (1, 2)
    assert plan.coverage["left"]["matched"] == 2
    assert plan.coverage["right"]["matched"] == 2
    assert plan.totals["qty"].unmatched == 12
    assert plan.totals["qty"].reassigned == 13
    assert len(plan.blocked_reasons) == 4
    clean = ar.preview_merge(
        left, right, on=["s", "id"], steps={"id": ["strip"]}, require_match="left"
    )
    assert not clean.blocked and clean.coverage["left"]["rate"] == 1


def test_complete_coverage_does_not_override_null_or_many_to_many_protections():
    frame = pd.DataFrame({"id": pd.Series([None, 1, 1], dtype="Int64")})
    plan = ar.preview_merge(frame, frame, on="id", require_match="both")
    assert plan.coverage["left"]["rate"] == plan.coverage["right"]["rate"] == 1
    assert plan.null_matches == 1 and plan.many_to_many_keys == 1
    assert len(plan.blocked_reasons) == 2
    with pytest.raises(ar.ProtectionError):
        plan.apply(frame, frame, confirm=True)


def test_exact_unmatched_amounts_and_private_aggregate_exports():
    big = 2**64 - 1
    left = pd.DataFrame(
        {
            "secret_key": [1, 2, 3],
            # Avoid float inference for mixed-size integers in pandas 1.5.
            "bank_balance": pd.Series([1, big, big], dtype="uint64").astype("UInt64"),
        }
    )
    right = pd.DataFrame({"secret_key": [1]})
    p = ar.preview_merge(
        left, right, on="secret_key", protect=["bank_balance"], require_match="left"
    )
    assert p.totals["bank_balance"].unmatched == 2 * big
    expected = p.summary()
    assert "coverage" not in expected and "require_match" not in expected
    assert json.loads(p.to_json()) == expected
    extended = {**expected, "coverage": p.coverage, "require_match": "left"}
    assert p.summary(include_coverage=True) == extended
    assert json.loads(p.to_json(include_coverage=True)) == extended
    for secret in ("secret_key", "bank_balance", str(2 * big)):
        assert secret not in p.to_json(include_coverage=True) + str(p.diagnostics())
    assert str(2 * big) not in repr(p) + repr(p.totals["bank_balance"])
    assert ar.MergeTotal(Decimal(1), Decimal(1), Decimal(0)).unmatched == 0


@pytest.mark.parametrize("bad", [True, False, 1, ["left"], "", "none", "all", "LEFT"])
def test_invalid_required_match_never_silently_disables_protection(bad):
    frame = pd.DataFrame({"id": [1]})
    with pytest.raises(
        ValueError if isinstance(bad, str) else TypeError, match="require_match"
    ):
        ar.preview_merge(frame, frame, on="id", require_match=bad)


def test_near_full_or_near_zero_rates_do_not_round_to_endpoints(monkeypatch):
    left = pd.DataFrame({"id": [0] * 25_000 + [1]})
    right = pd.DataFrame({"id": [1] * 25_000 + [2]})
    monkeypatch.setattr(
        pd.DataFrame, "merge", lambda *a, **kw: pytest.fail("built join")
    )
    plan = ar.preview_merge(left, right, on="id", require_match="both")
    assert "1/25,001 (<0.01%)" in plan.report()
    assert "25,000/25,001 (>99.99%)" in plan.report()
    assert plan.blocked
