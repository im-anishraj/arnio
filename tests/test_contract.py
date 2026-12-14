"""Contract persistence, configuration validation and aggregate drift checks."""

import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

import arnio as ar


def rules(report):
    return {f.rule for f in report.findings}


@pytest.fixture
def sample():
    return pd.DataFrame(
        {
            "id": ["007", "008", "009", "011"],
            "status": ["private", "private", "x", "x"],
            "cost": [2, 5, 7, 20],
            "date": pd.date_range("2026-01-01", periods=4),
        }
    )


@pytest.mark.parametrize("extension", ["json", "yaml", "yml"])
def test_persist(sample, extension, tmp_path):
    if extension != "json":
        pytest.importorskip("yaml")
    c = sample.arnio.learn(
        key="id",
        immutable=["status"],
        impact="cost",
        allow_extra=False,
        drift=ar.DriftConfig(max_mean_change=None),
    )
    path = tmp_path / f"approved.{extension}"
    c.save(path)
    assert ar.load_contract(path) == ar.DataContract.load(path) == c
    assert ar.DataContract.from_json(c.to_json()) == c
    assert sample.arnio.guard(path, baseline=sample).status == "PASS"
    assert "private" not in path.read_text("utf-8")
    assert '"007"' not in c.to_json()
    with pytest.raises(FileExistsError):
        c.save(path)
    editable = c.to_dict()
    editable["drift"]["severity"] = "error"
    assert ar.DataContract.from_dict(editable).drift.severity == "error"
    assert c.drift.severity == "warning"


@pytest.mark.parametrize("bad", [0, False, 2, "1", None])
def test_reject_unsupported_version(sample, bad):
    with pytest.raises(ValueError):
        ar.DataContract.from_dict({**ar.learn(sample).to_dict(), "version": bad})


def test_malformed_contract(sample, tmp_path):
    c = ar.learn(sample, key="id")
    with pytest.raises(ValueError):
        c.save(tmp_path / "orders.txt")
    with pytest.raises(ValueError):
        ar.DataContract.from_json('{"key":"a","key":"b"}')
    for update in (
        {"rows": 0},
        {"key": "missing"},
        {"columns": None},
        {"drift": {}},
        {"allow_extra": 1},
        {"immutable": "id"},
        {"misspelling": True},
    ):
        with pytest.raises(ValueError):
            ar.DataContract.from_dict({**c.to_dict(), **update})
    for update in (
        {"name": "status"},
        {"kind": "unknown"},
        {"mean": float("inf")},
        {"bins": None},
        {"missing": -1},
        {"counts": [1]},
        {"counts": [True] * 7},
        {"mean": None, "bins": [], "counts": []},
    ):
        data = c.to_dict()
        data["columns"][2].update(update)
        with pytest.raises(ValueError):
            ar.DataContract.from_dict(data)


def test_yaml_safe_load(tmp_path):
    pytest.importorskip("yaml")
    p = tmp_path / "contract.yml"
    for data in (
        "version: 1\nversion: 2",
        "a: !!python/tuple [1, 2]",
        "invalid: [",
        "null",
    ):
        p.write_text(data, encoding="utf8")
        with pytest.raises(ValueError):
            ar.load_contract(p)


@pytest.mark.parametrize(
    "opts",
    [
        {"max_row_change": -1},
        {"max_mean_change": np.nan},
        {"max_null_increase": 1.2},
        {"max_distribution_shift": True},
        {"max_null_increase": "0.3"},
        {"severity": "notice"},
        {"max_distribution_shift": float("inf")},
        {"max_distribution_shift": -1},
    ],
)
def test_invalid_thresholds(opts):
    with pytest.raises(ValueError):
        ar.DriftConfig(**opts)


@pytest.mark.parametrize(
    "frame",
    [
        pd.DataFrame({"a": []}),
        pd.DataFrame({" ": [1]}),
        pd.DataFrame([[1, 2]], columns=["a", "a"]),
        pd.DataFrame({"a": [1, "s"]}, dtype=object),
        pd.DataFrame({"a": [[1]]}),
        pd.DataFrame({"a": [float("inf")]}),
        pd.DataFrame({1: [1]}),
        [{"id": 2}],
    ],
)
def test_invalid_reference(frame):
    with pytest.raises((ValueError, TypeError)):
        ar.learn(frame)


def test_structure(sample):
    c = ar.learn(sample)
    assert ar.guard(sample.iloc[::-1, ::-1], c).status == "PASS"
    assert ar.guard(sample.assign(more=1), c).passed
    assert "extra_column" in rules(
        ar.guard(sample.assign(more=1), replace(c, allow_extra=False))
    )
    assert ar.guard(sample.iloc[:0], c).blocked
    assert "missing_column" in rules(ar.guard(sample.drop(columns="status"), c))
    assert ar.guard(sample.assign(cost=sample.cost.astype(str)), c).blocked
    assert ar.guard(sample.assign(cost=[1, 2, 3, float("inf")]), c).blocked
    assert ar.guard(sample.assign(date="2026-01-01"), c).blocked


def test_numeric_drift_and_per_run_override():
    frame = pd.DataFrame({"a": [10, 10, 10, 10]})
    cfg = ar.DriftConfig(max_mean_change=0.2, max_distribution_shift=0.5)
    policy = ar.learn(frame, drift=cfg)
    assert ar.guard(frame.assign(a=[10, 10, 14, 14]), policy).status == "PASS"
    changed = frame.assign(a=[0, 0, 30, 30])
    r = ar.guard(changed, policy)
    assert r.passed and r.requires_review and r.status == "REVIEW"
    assert {f.rule: f.observed for f in r.findings} == {
        "mean_change": 0.5,
        "distribution_shift": 1,
    }
    assert ar.guard(changed, policy, drift=replace(cfg, severity="error")).blocked
    assert (
        ar.guard(
            changed,
            policy,
            drift=replace(cfg, max_mean_change=None, max_distribution_shift=None),
        ).status
        == "PASS"
    )
    assert policy.drift == cfg


def test_zero_reference_and_negative_mean():
    for x, y in [(0, 1), (-1, -2)]:
        old = pd.DataFrame({"v": [x] * 4})
        report = ar.guard(old.assign(v=y), ar.learn(old))
        assert "mean_change" in rules(report)
        assert "Infinity" not in report.to_json()
        assert json.loads(report.to_json())["warnings"] == 2


def test_missing_rate_is_absolute_increase_and_can_disable():
    a = pd.DataFrame({"a": ["x"] * 9 + [None]})
    b = a.assign(a=["x"] * 8 + [None] * 2)
    c = ar.learn(a, drift=ar.DriftConfig(max_null_increase=0.1))
    assert not ar.guard(b, c).findings
    r = ar.guard(b, c, drift=ar.DriftConfig(max_null_increase=0.09))
    assert [(f.rule, f.observed) for f in r.findings] == [("null_increase", 0.1)]
    assert not ar.guard(a.fillna("x"), c).findings
    assert "null_increase" in rules(ar.guard(a.assign(a=None), c))
    assert "new_values" in rules(ar.guard(a, ar.learn(a.assign(a=None))))


def test_category_shift_and_volume(sample):
    c = ar.learn(sample)
    r = ar.guard(sample.assign(status=["x", "other", "private", "private"]), c)
    assert r.findings[0].observed == 0.25
    assert r.findings[0].rule == "distribution_shift"
    r = ar.guard(pd.concat([sample, sample]), c)
    assert rules(r) == {"row_change"} and r.findings[0].observed == 1
    assert ar.guard(sample.assign(status=sample.status.astype("category")), c).passed


def test_high_cardinality_bounded_and_identifiers_are_text():
    data = pd.DataFrame(
        {
            "value": [f"secret{i}" for i in range(1000)],
            "code": ["001"] * 1000,
            "cost": ["5.0"] * 1000,
        }
    )
    c = ar.learn(data)
    assert len(c.to_json()) < 2048 and "secret" not in c.to_json()
    assert [k.kind for k in c.columns] == ["text", "text", "numeric_text"]
    assert ar.guard(data.assign(cost="bad"), c).blocked
    assert "mean_change" in rules(ar.guard(data.assign(cost="8.00"), c))


def test_markups_are_escaped_and_raw_values_excluded(capsys):
    col = "<script>alert(3)</script>"
    a = pd.DataFrame({col: ["secret", "x"]})
    r = ar.guard(a.assign(**{col: "private"}), ar.learn(a))
    r.show()
    assert capsys.readouterr().out.strip() == r.report()
    assert "&lt;script&gt;" in r.to_html() and col not in r.to_html()
    for text in [r.to_json(), r.to_html(), r.report()]:
        assert "secret" not in text and "private" not in text


def test_exact_threshold_and_order_independent_mean():
    frame = pd.DataFrame({"v": [0.30] * 10})
    c = ar.learn(
        frame, drift=ar.DriftConfig(max_mean_change=0.1, max_distribution_shift=None)
    )
    assert ar.guard(frame.assign(v=0.33), c).status == "PASS"
    assert ar.guard(frame.assign(v=0.33001), c).requires_review
    a = pd.DataFrame({"v": [1e19, 1.0, -1e19]})
    assert ar.guard(a.iloc[[0, 2, 1]], ar.learn(a)).status == "PASS"


def test_malformed_yaml_and_cli_errors(tmp_path, capsys):
    pytest.importorskip("yaml")
    from arnio.cli import main

    raw = tmp_path / "x.csv"
    raw.write_text("id\n1\n")
    config = tmp_path / "x.yaml"
    config.write_bytes(b"key: \x00")
    assert main(["guard", str(raw), "--contract", str(config)]) == 2
    assert "Invalid YAML" in capsys.readouterr().err


def test_overflowing_intermediate_sum_and_relative_difference():
    largest = float(np.finfo(np.float64).max)
    frame = pd.DataFrame({"value": [largest] * 3})
    contract = ar.learn(frame)
    assert ar.guard(frame, contract).status == "PASS"
    moved = ar.guard(frame.assign(value=-largest), contract)
    assert next(f.observed for f in moved.findings if f.rule == "mean_change") == 2.0
    huge = pd.Series([2**3000] * 3, dtype=object)
    integers = ar.learn(frame.assign(value=1))
    assert rules(ar.guard(frame.assign(value=huge), integers)) == {"invalid_values"}


@pytest.mark.parametrize("dtype", ["Int64", "boolean", "category", "string"])
def test_nullable_protected_fields(dtype):
    original = pd.DataFrame(
        {"key": [1, 2, 3], "value": pd.Series([1, None, 0], dtype=dtype)}
    )
    contract = ar.learn(original, key="key", immutable=["value"])
    assert ar.guard(original.iloc[::-1], contract, baseline=original).status == "PASS"
    filled = original.fillna({"value": original.value.iloc[0]})
    assert ar.guard(filled, contract, baseline=original).changed == 1
