"""Public API and adapter regressions for Arnio V2."""

from decimal import Decimal

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

import arnio as ar

AGE = ar.Schema({"age": ar.Int(min=0, max=150)})


def test_import_and_exports():
    for name in ("Schema", "validate", "check", "ValidationError", "clean",
                 "Pipeline", "profile", "suggest", "Int", "String", "Email"):
        assert hasattr(ar, name), name
    assert ar.__version__.startswith("2.")


def test_public_example():
    df = pd.DataFrame({"email": ["a@example.org", "bad", None],
                       "age": [25, -5, 200], "name": ["Alice", "Bob", "Chen"]})
    schema = ar.Schema({"email": ar.Email(nullable=False),
                        "age": ar.Int(min=0, max=150),
                        "name": ar.String(min_length=1)})
    before = df.copy(deep=True)
    result = ar.validate(df, schema)
    assert not result.passed and result.issues
    assert 0 <= ar.profile(df).quality_score <= 100
    ar.suggest(df)
    with pytest.raises(ar.ValidationError):
        ar.check(df, schema)
    assert_frame_equal(df, before)


@pytest.mark.parametrize("age,expected", [(-1, False), (0, True),
                                          (150, True), (151, False)])
def test_inclusive_bounds(age, expected):
    frame = pd.DataFrame({"age": [age]})
    assert bool(ar.validate(frame, AGE).passed) == expected
    assert bool(frame.arnio.is_valid(AGE)) == expected


@pytest.mark.parametrize("index", [
    pd.Index(["customer-A", "customer-B"]),
    pd.Index([7, 7]),
    pd.Index(["001", "1"]),
    pd.date_range("2026-01-01", periods=2),
    pd.MultiIndex.from_tuples([("A", 1), ("A", 2)]),
])
def test_only_bad_value_is_reported(index):
    df = pd.DataFrame({"age": [-1, 24]}, index=index)
    result = ar.validate(df, AGE)
    assert not result.passed
    problems = [x for x in result.issues if x.column == "age"]
    assert [(x.row_index, x.value) for x in problems] == [(0, -1)]


def test_adapter_limit_with_duplicate_labels():
    from arnio.adapt._pandas import PandasAdapter
    df = pd.DataFrame({"age": [-1, 24]}, index=[7, 7])
    issues = PandasAdapter(df).check_per_value("age", ar.Int(min=0), max_issues=1)
    assert len(issues) == 1 and issues[0].value == -1


@pytest.mark.parametrize("pattern", [r"^[A-Z]{3}$", r"^[A-Z]{3,5}$"])
def test_quantifiers_in_diagnostic(pattern):
    df = pd.DataFrame({"code": ["AB", "ABC"]})
    result = ar.validate(df, ar.Schema({"code": ar.String(pattern=pattern)}))
    assert not result.passed
    assert any(x.value == "AB" for x in result.issues)


def test_mixed_values_not_silently_lost():
    df = pd.DataFrame({"key": pd.Series([" x ", 7, None], dtype=object)})
    before = df.copy(deep=True)
    out = ar.clean(df, ["strip_whitespace"])
    assert_frame_equal(df, before)
    assert out.iloc[0, 0] == "x"
    assert pd.notna(out.iloc[1, 0]) and out.iloc[1, 0] == 7
    assert pd.isna(out.iloc[2, 0])


def test_repeatable_cleaning_and_original_input():
    df = pd.DataFrame({"name": [" ALICE ", "alice", " Bob "]})
    before = df.copy(deep=True)
    steps = ["strip_whitespace", ("normalize_case", {"case": "lower"}),
             "drop_duplicates"]
    once = ar.clean(df, steps)
    assert once["name"].tolist() == ["alice", "bob"]
    assert_frame_equal(once, ar.Pipeline(steps).run(df))
    assert_frame_equal(once, ar.clean(once, steps))
    assert_frame_equal(df, before)


def test_rejected_step_does_not_modify_source():
    df = pd.DataFrame({"name": [" Jane "]})
    before = df.copy(deep=True)
    with pytest.raises((ar.ArnioError, ValueError, KeyError)):
        ar.clean(df, ["strip_whitespace", "no_such_audit_step"])
    assert_frame_equal(df, before)


def test_empty_frame_keeps_named_column():
    empty = pd.DataFrame({"name": pd.Series([], dtype="string")})
    out = ar.clean(empty, ["strip_whitespace"])
    assert out.empty and list(out.columns) == ["name"]


def test_dict_and_records_agree():
    assert not ar.validate({"age": [-1, 24]}, AGE).passed
    assert not ar.validate([{"age": -1}, {"age": 24}], AGE).passed


def test_yaml_round_trip_when_installed():
    pytest.importorskip("yaml")
    pipe = ar.Pipeline(["strip_whitespace", "drop_duplicates"])
    df = pd.DataFrame({"name": [" a ", "a"]})
    assert_frame_equal(pipe.run(df), ar.Pipeline.from_yaml(pipe.to_yaml()).run(df))


@pytest.mark.parametrize("limit,positions", [(None, [1, 3]), (0, []), (1, [1]), (2, [1, 3])])
def test_adapter_positions_after_nulls(limit, positions):
    from arnio.adapt._pandas import PandasAdapter

    frame = pd.DataFrame(
        {"age": pd.array([None, -2, 5, -1], dtype="Int64")},
        index=["x", "y", "x", "y"],
    )
    before = frame.copy(deep=True)
    issues = PandasAdapter(frame).check_per_value("age", ar.Int(min=0), max_issues=limit)
    assert [i.row_index for i in issues] == positions
    assert [i.value for i in issues] == [-2, -1][:limit]
    assert_frame_equal(frame, before)


def test_non_vectorized_field_uses_positions_too():
    from arnio.adapt._pandas import PandasAdapter

    class ExampleRule:
        severity = ar.Int().severity

        def validate_value(self, val):
            return "Negative" if val < 0 else None

    frame = pd.DataFrame({"v": [None, -1, -2]}, index=["bad", "bad", "bad"])
    found = PandasAdapter(frame).check_per_value("v", ExampleRule(), max_issues=1)
    assert [(x.row_index, x.value) for x in found] == [(1, -1)]


@pytest.mark.parametrize("method", ["strip_whitespace", "normalize_case", "standardize_missing"])
def test_empty_selection_is_a_noop(method):
    from arnio.adapt._pandas import PandasAdapter

    frame = pd.DataFrame({"v": [" X ", "N/A", "ABC"]})
    before = frame.copy(deep=True)
    getattr(PandasAdapter(frame), method)(columns=[])
    assert_frame_equal(frame, before)


@pytest.mark.parametrize("method", ["strip_whitespace", "normalize_case", "standardize_missing"])
def test_bad_selection_fails_before_mutation(method):
    from arnio.adapt._pandas import PandasAdapter

    frame = pd.DataFrame({"v": [" X ", "N/A", "ABC"]})
    before = frame.copy(deep=True)
    with pytest.raises(KeyError, match="Unknown text columns"):
        getattr(PandasAdapter(frame), method)(columns=["v", "missing"])
    assert_frame_equal(frame, before)


@pytest.mark.parametrize("case,expected", [("lower", "ab"), ("upper", "AB"), ("title", "Ab")])
def test_mixed_case_operations_preserve_values(case, expected):
    from arnio.adapt._pandas import PandasAdapter

    frame = pd.DataFrame({"v": pd.Series(["aB", 1, None, b"XY", pd.NA, True], dtype=object)})
    frame.index = [8] * len(frame)
    PandasAdapter(frame).normalize_case(case=case)
    assert frame.iat[0, 0] == expected
    assert isinstance(frame.iat[1, 0], int) and frame.iat[1, 0] == 1
    assert frame.iat[2, 0] is None
    assert frame.iat[3, 0] == b"XY"
    assert frame.iat[4, 0] is pd.NA
    assert frame.iat[5, 0] is True


def test_reject_duplicate_column_names():
    from arnio.adapt._pandas import PandasAdapter

    frame = pd.DataFrame([["a", "B"]], columns=["v", "v"])
    with pytest.raises(ValueError, match="unique"):
        PandasAdapter(frame).strip_whitespace()


def test_pattern_literals_do_not_expand_template_fields():
    from arnio.adapt._pandas import PandasAdapter

    pattern = r"^x{2,4}\{value\}$"
    frame = pd.DataFrame({"v": ["xx{value}", "bad"]}, index=[9, 9])
    errors = PandasAdapter(frame).check_per_value("v", ar.String(pattern=pattern))
    assert len(errors) == 1 and errors[0].row_index == 1
    assert "{2,4}" in errors[0].message


@pytest.mark.parametrize("cap", [0, 1, 2, None])
def test_warning_cannot_hide_a_later_error(cap):
    frame = pd.DataFrame({"age": ["invalid"]})
    result = ar.validate(frame, AGE, max_errors=cap)
    assert not result.passed
    if cap == 0:
        assert result.issue_count == 0 and result.errors_hidden
        assert "failed" in result.to_html().lower()
        assert "failed" in result.to_markdown().lower()
    else:
        assert any(issue.severity == "error" for issue in result.issues)
    with pytest.raises(ar.ValidationError):
        ar.check(frame, AGE, max_errors=cap)


def test_only_warnings_at_zero_cap_still_pass():
    frame = pd.DataFrame({"age": [-1]})
    schema = {"age": ar.Int(min=0, severity="warning")}
    assert ar.validate(frame, schema, max_errors=0).passed
    ar.check(frame, schema, max_errors=0)


@pytest.mark.parametrize("limit", [-1, 1.1, True])
def test_invalid_limits(limit):
    with pytest.raises(ValueError, match="max_errors"):
        ar.validate(pd.DataFrame({"age": [1]}), AGE, max_errors=limit)


def test_duplicate_columns_return_structured_failure():
    frame = pd.DataFrame([[1, -1]], columns=["age", "age"])
    result = ar.validate(frame, AGE)
    assert not result.passed
    assert result.issues[0].rule == "unique_column_names"


@pytest.mark.parametrize("value", ["bad", "1.2", 0.5, Decimal("1.2"), float("inf"), float("-inf")])
def test_unbounded_integer_still_checks_type(value):
    result = ar.validate({"age": [value]}, {"age": ar.Int()})
    assert not result.passed


def test_integer_limits_do_not_coerce_exact_text_through_float():
    frame = pd.DataFrame({"id": ["9007199254740993", "no"]})
    result = ar.validate(frame, {"id": ar.Int(max=9007199254740992)})
    assert {i.row_index for i in result.issues if i.rule == "value_validation"} == {0, 1}


def test_unbounded_float_requires_finite_values():
    assert not ar.validate({"v": [float("inf")]}, {"v": ar.Float()}).passed
    assert ar.validate({"v": [None, 1.0]}, {"v": ar.Float()}).passed


def test_notebook_tables_show_literal_text():
    frame = pd.DataFrame({"<label>": ["<value>"]})
    rendered = ar.validate(frame, {"<label>": ar.Int()}).to_html()
    assert "&lt;label&gt;" in rendered and "&lt;value&gt;" in rendered
    assert "<label>" not in rendered
    profile = ar.profile(frame)._repr_html_()
    assert "&lt;label&gt;" in profile and "<label>" not in profile
