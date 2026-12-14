"""Join safety across successive imports, including the command-line interface."""

import json
import sys
from dataclasses import replace
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

import arnio as ar
from arnio import cli


@pytest.fixture
def orders():
    return pd.DataFrame(
        {
            "order": [101, 102, 103],
            "customer_id": ["AC7", "b2", "c3"],
            "amount": [8000, 5000, 2000],
        },
        index=[5, 5, 9],
    )


def contract(orders):
    return ar.learn(orders, key="order", immutable=["customer_id"], impact="amount")


def test_allow_growth_block_changed_owner(orders):
    approved = orders.copy(deep=True)
    policy = contract(orders)
    added = pd.concat(
        [orders, pd.DataFrame({"order": [104], "customer_id": ["b2"], "amount": [900]})]
    )
    for a, n in ((orders, 0), (orders.iloc[::-1], 0), (added, 1)):
        r = a.arnio.guard(policy, baseline=orders)
        assert r.passed and (r.added, r.removed, r.changed, r.impact_total) == (
            n,
            0,
            0,
            0,
        )
        if not n:
            assert r.status == "PASS"
        b = a.assign(customer_id=a.customer_id.str.lower())
        before = b.copy(deep=True)
        r = ar.guard(b, policy, baseline=orders)
        assert r.blocked and not r.passed and r.status == "BLOCKED"
        assert (r.added, r.removed, r.changed, r.impact_total) == (n, 0, 1, 8000)
        assert json.loads(r.to_json())["impact_total"] == "8000"
        assert "1 matched record." in r.report()
        assert "AC7" not in r.report() and "ac7" not in r.to_html()
        pd.testing.assert_frame_equal(b, before)
    pd.testing.assert_frame_equal(orders, approved)


def test_no_double_count_and_exact_baseline_amounts(orders):
    a = orders.assign(
        amount=[Decimal("0.1"), Decimal("0.2"), Decimal("0.4")], store=[1, 1, 2]
    )
    c = ar.learn(a, key="order", immutable=["customer_id", "store"], impact="amount")
    b = a.assign(
        customer_id=["c3", "b2", "c3"], store=[2, 2, 2], amount=[Decimal("1")] * 3
    )
    r = ar.guard(b, c, baseline=a)
    assert r.changed == 2 and r.impact_total == Decimal("0.3")
    assert [f.count for f in r.findings if f.rule == "immutable_changed"] == [1, 2]


@pytest.mark.parametrize(
    "keys",
    [
        [1, 2, 2],
        ["a", None, "b"],
        ["a", " ", "b"],
        [True, False, True],
        [0.0, 1.0, 2.0],
    ],
)
def test_invalid_keys(orders, keys):
    b = orders.assign(order=keys)
    with pytest.raises(ValueError):
        contract(b)
    assert ar.guard(b, contract(orders), baseline=orders).blocked
    with pytest.raises(ValueError):
        ar.guard(orders, contract(orders), baseline=b)


@pytest.mark.parametrize(
    "opts",
    [
        {"key": "missing"},
        {"immutable": ["customer_id"]},
        {"key": "order", "immutable": ["order"]},
        {"key": "order", "immutable": "customer_id"},
        {"impact": "amount"},
        {"key": "order", "immutable": ["customer_id", "customer_id"]},
        {"key": "order", "immutable": ["x"]},
        {"key": "order", "immutable": ["amount"], "impact": "customer_id"},
    ],
)
def test_invalid_options(orders, opts):
    with pytest.raises((ValueError, TypeError)):
        ar.learn(orders, **opts)


def test_missing_baseline_and_columns(orders):
    c = contract(orders)
    with pytest.raises(ValueError, match="baseline"):
        ar.guard(orders, c)
    with pytest.raises(ValueError):
        ar.guard(orders, c, baseline=orders.drop(columns="amount"))
    with pytest.raises(ValueError):
        ar.guard(orders, ar.learn(orders), baseline=orders)
    for name in orders:
        assert ar.guard(orders.drop(columns=name), c, baseline=orders).blocked
    assert ar.guard(orders.assign(amount=None), c, baseline=orders).blocked
    assert ar.guard(orders.iloc[:2], c, baseline=orders).removed == 1
    assert ar.guard(orders.iloc[:2], c, baseline=orders).blocked
    assert ar.guard(
        orders.iloc[:2], replace(c, allow_removals=True), baseline=orders
    ).passed
    assert ar.guard(orders, ar.learn(orders, key="order")).added is None


def test_exact_integer_keys_and_nullable_fields():
    a = pd.DataFrame(
        {
            "order": [2**53, 2**53 + 1, 2**53 + 2],
            "owner": pd.array(["a", None, "c"], dtype="string"),
        }
    )
    c = ar.learn(a, key="order", immutable=["owner"])
    b = a.iloc[::-1].astype({"order": "uint64"})
    assert ar.guard(b, c, baseline=a).status == "PASS"
    b.iloc[1, 1] = "a"
    assert ar.guard(b, c, baseline=a).changed == 1
    b.iloc[0, 0] = 2**53 + 3
    assert ar.guard(b, c, baseline=a).removed == 1


def test_randomized_key_matching_against_dictionary_oracle():
    rng = np.random.default_rng(42)
    for _ in range(32):
        old = rng.choice(200, size=100, replace=False)
        new = rng.choice(200, size=100, replace=False)
        a = pd.DataFrame(dict(order=old, customer_id=old % 7, amount=old + 1))
        b = pd.DataFrame(
            dict(order=new, customer_id=new % 7 + (new % 3 == 1), amount=new * 2)
        )
        r = ar.guard(b, contract(a), baseline=a)
        changed = {k for k in set(old) & set(new) if k % 3 == 1}
        assert r.changed == len(changed)
        assert r.added == len(set(new) - set(old))
        assert r.removed == len(set(old) - set(new))
        assert r.impact_total == sum(int(k) + 1 for k in changed)


def test_cli(tmp_path, capsys):
    old = tmp_path / "orders.csv"
    new = tmp_path / "today.csv"
    path = tmp_path / "orders.arnio.json"
    old.write_text("id,customer_id,cost\n007,AC7,0.10\n7,z,0.20\n", encoding="utf8")
    new.write_text(
        "id,customer_id,cost\n7,b,0.20\n007,ac7,0.10\n008,c,3.5\n", encoding="utf8"
    )
    learn = [
        "learn",
        str(old),
        "--key",
        "id",
        "--immutable",
        "customer_id",
        "--impact",
        "cost",
    ]
    assert cli.main(learn) == 0
    assert path.exists()
    assert cli.main(learn) == 2
    check = ["guard", str(new), "--contract", str(path)]
    assert cli.main(check) == 2
    capsys.readouterr()
    compared = [*check, "--baseline", str(old)]
    assert cli.main([*compared, "--json"]) == 1
    output = capsys.readouterr()
    assert not output.err
    data = json.loads(output.out)
    assert (
        data["impact_total"] == "0.30" and data["changed"] == 2 and data["added"] == 1
    )
    report = tmp_path / "report.html"
    assert cli.main([*compared, "--html", str(report)]) == 1
    assert "BLOCKED" in report.read_text(encoding="utf8")
    assert cli.main([*compared, "--html", str(old)]) == 2
    assert "AC7" in old.read_text(encoding="utf8")
    capsys.readouterr()
    assert (
        cli.main(
            [
                "guard",
                str(old),
                "--contract",
                str(path),
                "--baseline",
                str(old),
                "--html",
            ]
        )
        == 0
    )
    assert "<!doctype html>" in capsys.readouterr().out


def test_cli_warning_and_overrides(tmp_path, capsys):
    path = tmp_path / "orders.csv"
    path.write_text("id,a\n1,10\n2,10\n", encoding="utf8")
    target = tmp_path / "custom.json"
    learn = [
        "learn",
        str(path),
        "--key",
        "id",
        "--max-distribution-shift",
        "off",
        "--strict",
    ]
    assert cli.main([*learn, "--json"]) == 0
    policy = ar.DataContract.from_json(capsys.readouterr().out)
    assert policy.drift.max_distribution_shift is None and not policy.allow_extra
    assert cli.main([*learn, "-o", str(target)]) == 0
    path.write_text("id,a\n1,20\n2,20\n", encoding="utf8")
    args = ["guard", str(path), "--contract", str(target)]
    assert cli.main(args) == 0
    assert "REVIEW" in capsys.readouterr().out
    assert cli.main([*args, "--fail-on-warning"]) == 1
    assert cli.main([*args, "--drift-severity", "error"]) == 1
    assert cli.main([*args, "--fail-on-warning", "--max-mean-change", "1"]) == 0
    for bad in ("NaN", "inf", "-1", "no"):
        assert cli.main([*args, "--max-row-change", bad]) == 2
    target.write_text("{}", encoding="utf8")
    assert cli.main(args) == 2


def test_json_works_without_yaml(orders, monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "yaml", None)
    c = contract(orders)
    c.save(tmp_path / "a.json")
    with pytest.raises(ImportError, match="arnio"):
        c.save(tmp_path / "a.yml")
    assert ar.load_contract(tmp_path / "a.json") == c
