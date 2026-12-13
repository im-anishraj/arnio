"""Checks for lossless report rendering and helpful input diagnostics."""

import json

import pandas as pd
import pytest

import arnio as ar


def reject_nonfinite(token):
    pytest.fail(f"Non-standard JSON constant {token}")


@pytest.mark.parametrize("value", [float("inf"), float("-inf")])
def test_validation_and_profile_use_strict_json(value):
    f = pd.DataFrame({"x": [value]})
    result = ar.validate(f, {"x": ar.Float()})
    parsed = json.loads(result.to_json(), parse_constant=reject_nonfinite)
    assert not parsed["passed"] and parsed["issues"][0]["value"] == str(value)
    report = ar.profile(f)
    column = json.loads(report.to_json(), parse_constant=reject_nonfinite)["columns"][
        "x"
    ]
    assert column["numeric_stats"]["mean"] is None
    assert column["top_values"] == {str(value): 1}


def test_distinct_top_values_keep_counts_even_when_labels_collide():
    data = pd.Series([1, "1", "1", "int:1"], dtype=object)
    report = ar.profile(pd.DataFrame({"x": data}))
    assert report.columns["x"].top_values == {1: 1, "1": 2, "int:1": 1}
    exported = report.to_dict()["columns"]["x"]["top_values"]
    assert sorted(exported.values()) == [1, 1, 2]
    assert json.loads(report.to_json())["columns"]["x"]["top_values"] == exported
    simple = ar.profile({"x": [1, 1, 2]})
    assert simple.to_dict()["columns"]["x"]["top_values"] == {"1": 2, "2": 1}


def test_report_markdown_keeps_one_line_per_row():
    label = "a|b\r\n<c>"
    f = pd.DataFrame({label: [1, 2]})
    result = ar.validate(f, {label: ar.Int(min=2)})
    for report, separators in [(result, 5), (ar.profile(f), 7)]:
        table = [
            line for line in report.to_markdown().splitlines() if line.startswith("|")
        ]
        assert len(table) == 3 and table[2].count("|") == separators
        assert "a" in table[2] and "b" in table[2] and "&lt;c&gt;" in table[2]


def test_duplicate_column_names_have_an_actionable_error():
    f = pd.DataFrame([[1, 2]], columns=["x", "x"])
    for function in (ar.profile, ar.suggest):
        with pytest.raises(ValueError, match=r"(?i)duplicate|unique"):
            function(f)


def test_fill_suggestion_prompts_for_a_value():
    f = pd.DataFrame({"x": [None, None, 3]})
    fill = next(s for s in ar.suggest(f) if s["step"] == "fill_nulls")
    assert fill["required_params"] == ["value"]
    step = (fill["step"], {**fill["params"], "value": 0})
    assert ar.clean(f, [step])["x"].tolist() == [0, 0, 3]
