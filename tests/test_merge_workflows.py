"""End-to-end merge policies for developers, analysts and data teams."""

from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

import arnio as ar


def test_deployments_must_reference_a_build_of_the_same_service():
    builds = pd.DataFrame(
        {
            "service": ["api", "worker", "api"],
            "build": [41, 41, 42],
            "passed": [True, True, True],
        }
    )
    deploys = pd.DataFrame(
        {
            "service": ["worker", " api ", "worker", "worker"],
            "build": [41, 42, 42, 42],
            "region": ["eu", "us", "ap", "eu"],
            "requests": [50, 100, 200, 300],
        }
    )
    opts = dict(
        on=["service", "build"],
        validate="m:1",
        require_match="left",
        steps={"service": ["strip"]},
        protect=["requests"],
    )
    plan = deploys.arnio.preview_merge(builds, **opts)
    assert plan.unmatched_left == (2, 3)
    assert plan.coverage["left"]["matched"] == 2
    assert plan.totals["requests"].unmatched == 500
    assert plan.totals["requests"].before == plan.totals["requests"].after
    with pytest.raises(ar.ProtectionError):
        plan.apply(deploys, builds, confirm=True)

    fixed = pd.concat(
        [
            builds,
            pd.DataFrame({"service": ["worker"], "build": [42], "passed": [True]}),
        ],
        ignore_index=True,
    )
    valid = ar.preview_merge(deploys, fixed, **opts)
    assert valid.unmatched_right == (0,) and not valid.blocked
    expected = deploys.assign(service=deploys.service.str.strip()).merge(
        fixed, on=opts["on"], how="left"
    )
    pd.testing.assert_frame_equal(valid.apply(deploys, fixed, confirm=True), expected)


def test_ml_evaluation_refuses_silently_inflated_accuracy():
    labels = pd.DataFrame({"sample_id": [1, 2, 3, 4], "label": [0, 1, 0, 1]})
    scores = pd.DataFrame({"sample_id": [4, 2, 1, 3], "pred": [0, 1, 0, 0]})
    opts = dict(on="sample_id", how="inner", validate="1:1", require_match="both")
    correct = ar.preview_merge(labels, scores, **opts).apply(labels, scores)
    assert correct.label.eq(correct.pred).mean() == 0.75
    # One prediction was written under an ID outside the evaluation split.
    wrong = scores.assign(sample_id=[5, 2, 1, 3])
    naive = labels.merge(wrong, on="sample_id", validate="1:1")
    assert naive.label.eq(naive.pred).mean() == 1.0
    plan = ar.preview_merge(labels, wrong, **opts)
    assert plan.unmatched_left == (3,) and plan.unmatched_right == (0,)
    assert plan.coverage["left"]["rate"] == plan.coverage["right"]["rate"] == 0.75
    with pytest.raises(ar.ProtectionError):
        plan.apply(labels, wrong, confirm=True)


def test_event_attribution_requires_enrollment_for_each_experiment():
    # Only events require an enrollment. Users with no events are valid.
    assignments = pd.DataFrame(
        {
            "test": ["nav", "nav", "search"],
            "user": [7, 8, 9],
            "variant": ["A", "B", "B"],
        }
    )
    events = pd.DataFrame(
        {
            "test": ["nav", "search", "nav", "nav"],
            "user": [7, 7, 7, 8],
            "clicks": [1, 100, 3, 2],
        }
    )
    opts = dict(on=["test", "user"], how="right", validate="1:m", require_match="right")
    plan = ar.preview_merge(assignments, events, **opts)
    assert plan.blocked and plan.unmatched_right == (1,)
    assert plan.coverage["right"]["matched"] == 3
    assert plan.coverage["left"]["matched"] == 2
    attributed = events.drop(index=1)
    safe = ar.preview_merge(assignments, attributed, **opts)
    assert safe.unmatched_left == (2,) and not safe.blocked
    result = safe.apply(assignments, attributed, confirm=True)
    assert result.groupby("variant").clicks.sum().to_dict() == {"A": 4, "B": 2}


def test_ledger_reconciliation_requires_matches_even_when_amounts_net_to_zero():
    ledger = pd.DataFrame(
        {
            "entry": ["a", "b", "c"],
            "currency": ["GBP", "GBP", "GBP"],
            "amount": [Decimal("1.00"), Decimal("1500.01"), Decimal("-1500.01")],
        }
    )
    settlements = pd.DataFrame({"entry": ["a", "b"], "currency": ["GBP", "USD"]})
    plan = ar.preview_merge(
        ledger,
        settlements,
        on=["entry", "currency"],
        how="inner",
        require_match="both",
        protect=["amount"],
        validate="1:1",
    )
    amounts = plan.totals["amount"]
    assert amounts.unmatched == Decimal("0.00") and amounts.after == amounts.before
    assert (
        plan.blocked and plan.unmatched_left == (1, 2) and plan.unmatched_right == (1,)
    )


def test_sensor_pipeline_counts_unmatched_measurements_across_batches():
    # Each station numbers its own sensors. One calibration is absent.
    n = 100_000
    seq = np.arange(n, dtype=np.int64)
    readings = pd.DataFrame(
        {"station": seq // 100 % 10, "sensor": seq % 100, "seconds": seq % 7 + 1}
    )
    keys = ["station", "sensor"]
    calibration = readings[keys].drop_duplicates().assign(scale=2)
    incomplete = calibration.drop(index=321)
    plan = ar.preview_merge(
        readings,
        incomplete,
        on=keys,
        require_match="left",
        protect=["seconds"],
        validate="m:1",
    )
    reference = readings.merge(incomplete, on=keys, how="left", indicator=True)
    missing = reference.loc[reference["_merge"] == "left_only"]
    assert plan.blocked and plan.expected_rows == n
    assert plan.unmatched_left == tuple(range(321, n, 1000))
    assert plan.totals["seconds"].unmatched == int(missing.seconds.sum())
    assert (
        plan.coverage["left"]["rate"] == 0.999 and plan.coverage["right"]["rate"] == 1
    )
    fixed = ar.preview_merge(
        readings, calibration, on=keys, require_match="both", validate="m:1"
    )
    pd.testing.assert_frame_equal(
        fixed.apply(readings, calibration),
        readings.merge(calibration, on=keys, how="left"),
    )
