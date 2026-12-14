"""Exercise Data Doctor on typed frames, the local CSV path and reports."""

from __future__ import annotations

import json
import warnings
from html import escape

import pandas as pd
import pytest

import arnio as ar
from arnio import cli


def test_doctor_counts_and_order_without_changing_source(capsys):
    df = pd.DataFrame(
        {
            "id": ["01", "02", "03", "04", "05", "05"],
            "amount": [10, 11, 12, 1000, 10, 10],
            "customerEmail": ["wrong", "ok@example.org", None, "bad", None, None],
            "tag": ["secret", "x", "y", "z", "q", "q"],
        },
        index=[3, 1, 1, 2, 0, 0],
    )
    before = df.copy(deep=True)
    result = df.arnio.doctor(key="id")
    assert isinstance(result, ar.DoctorReport)
    data = json.loads(result.to_json())
    assert data == result.summary() == ar.doctor(df, key="id").summary()
    assert not data["passed"]
    assert data["rows"] == 6 and data["columns"] == 4
    assert data["missing_values"] == 3
    assert data["duplicate_rows"] == 1
    assert data["invalid_emails"] == 2
    assert data["outliers"] == 1
    assert data["severity_counts"]["error"] == 2
    assert sum(data["severity_counts"].values()) == len(result.findings)
    assert result.findings[0].issue == "Repeated key"
    result.show()
    assert capsys.readouterr().out == result.report() + "\n"
    assert "secret" not in result.report() + result.to_html() + result.to_json()
    pd.testing.assert_frame_equal(df, before)


@pytest.mark.parametrize(
    "frame", [pd.DataFrame(), pd.DataFrame(columns=["x"]), pd.DataFrame(index=[0, 1])]
)
def test_empty_inputs_are_errors_without_warnings(frame):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = ar.doctor(frame)
        assert not result.passed
        assert result.findings[0].issue == "Empty dataset"
        assert result.potential_savings_percent == 0
        assert "Empty dataset" in result.to_html()


@pytest.mark.parametrize(
    "name", ["email", "E-Mail", "USER_EMAIL", "contactEmailAddress", "email address"]
)
def test_email_check_uses_the_schema_rule_and_skips_nulls(name):
    values = ["a@b.org", "a@localhost", " a@b.org", "bad", None, ""]
    report = ar.doctor(pd.DataFrame({name: values}))
    assert report.summary()["invalid_emails"] == sum(
        ar.Email().validate_value(v) is not None for v in values if v is not None
    )
    assert report.passed
    assert (
        ar.doctor(pd.DataFrame({"email_status": ["not an address"]})).summary()[
            "invalid_emails"
        ]
        == 0
    )


@pytest.mark.parametrize(
    "dtype", ["int64", "Float64", "Int64", "UInt64", "string", "object"]
)
def test_outliers_are_review_only_and_the_code_selects_the_correct_rows(dtype):
    df = pd.DataFrame({"value": pd.Series([10, 11, 12, 13, 14, 900], dtype=dtype)})
    report = ar.doctor(df)
    (issue,) = [f for f in report.findings if f.issue == "Potential outliers"]
    assert issue.count == 1 and report.passed
    namespace = {"ar": ar, "pd": pd, "df": df}
    setup, expression = issue.code.rsplit("\n", 1)
    exec(setup, namespace)
    assert eval(expression, namespace).index.tolist() == [5]
    pd.testing.assert_frame_equal(report.preview(df).apply(df), df)


def test_duplicate_removal_requires_review():
    df = pd.DataFrame({"value": [1, 2, 2]})
    report = ar.doctor(df)
    assert not report.passed
    plan = report.preview(df)
    with pytest.raises(ValueError, match="confirm"):
        plan.apply(df)
    pd.testing.assert_frame_equal(plan.apply(df, confirm=True), df.drop_duplicates())


@pytest.mark.parametrize(
    "name", ["id", "product_id", "zipCode", "departmentCode", "phoneNumber"]
)
def test_identifiers_are_not_numeric_measurements(name):
    values = [1, 2, 3, 4, 9999]
    df = pd.DataFrame(
        {name: values, "ref": values, "padded": ["001", "002", "003", "004", "999"]}
    )
    assert ar.doctor(df, key="ref").summary()["outliers"] == 0


def test_small_sets_nonfinite_data_and_unsafe_integer_precision():
    df = pd.DataFrame(
        {
            "sparse": [1, 2, 3, 1000, None, None, None],
            "price": [1, 2, 3, 4, 500, float("inf"), -float("inf")],
            "big": pd.Series([1, 2, 3, 4, 5, 6, 2**64 - 1], dtype="uint64"),
            "boolean": pd.Series(
                [False, True, True, True, True, None, True], dtype="boolean"
            ),
        }
    )
    report = ar.doctor(df)
    assert [
        (f.column, f.count) for f in report.findings if f.issue == "Potential outliers"
    ] == [("price", 1)]
    assert any(f.issue == "Infinite values" and f.count == 2 for f in report.findings)
    assert "Infinity" not in report.to_json()
    assert not any(
        f.column == "big" and f.issue == "Memory opportunity" for f in report.findings
    )


def test_object_integers_outside_float_range_keep_distinct_counts():
    data = pd.DataFrame({"n": pd.Series([1, 2, 3, 4, 10**350], dtype=object)})
    summary = ar.doctor(data).summary()
    assert summary["outliers"] == 0
    assert summary["profiles"][0]["distinct"] == 5


@pytest.mark.parametrize("dtype", ["Sparse[int64]", "Sparse[float64]"])
def test_sparse_duplicate_counts_and_key_checks(dtype):
    data = pd.DataFrame({"n": pd.Series([1, 1, 2, 3, 4, 100], dtype=dtype)})
    data.index = [0, 0, 0, 1, 2, 3]
    before = data.copy(deep=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = ar.doctor(data)
        assert result.summary()["duplicate_rows"] == 1
        assert result.summary()["outliers"] == 1
        keyed = ar.doctor(data, key="n")
        assert any(f.issue == "Repeated key" and f.count == 2 for f in keyed.findings)
    assert before.dtypes.equals(data.dtypes)
    pd.testing.assert_frame_equal(before.sparse.to_dense(), data.sparse.to_dense())


def test_aggregate_inspection_keeps_profile_scores_and_skips_value_counts(monkeypatch):
    frame = pd.DataFrame({"name": ["a", "b", None, " "], "n": [1, 2, 2, 3]})
    full = ar.profile(frame)
    assert full.columns["n"].top_values[2] == 2
    monkeypatch.setattr(
        pd.Series,
        "value_counts",
        lambda *args, **kwargs: pytest.fail("unnecessary raw values"),
    )
    assert (
        ar.inspect(frame).quality_score
        == ar.doctor(frame).quality_score
        == full.quality_score
    )


def test_mixed_types_and_numeric_text():
    df = pd.DataFrame(
        {
            "qty": ["1", "2", "3", "bad", "4", None],
            "size": pd.Series([1, "medium", pd.NA, 2, False, 1], dtype=object),
            "status": ["ok", "bad", "x", "y", "1", "2"],
        }
    )
    report = ar.doctor(df)
    assert report.summary()["mixed_type_columns"] == 2
    assert [
        (f.issue, f.column, f.count)
        for f in report.findings
        if f.issue.startswith("Mixed")
    ] == [("Mixed value types", "size", 2), ("Mixed numeric text", "qty", 1)]


@pytest.mark.parametrize("dtype", ["int64", "Int64", "UInt64"])
def test_memory_estimate_matches_measured_candidates_including_index(dtype):
    df = pd.DataFrame(
        {
            "Index": pd.Series(["one", "two"] * 300, dtype=object),
            "n": pd.Series([1, 2] * 300, dtype=dtype),
            "key": range(600),
        }
    )
    before = df.copy(deep=True)
    result = ar.doctor(df, key="key")
    total = int(df.memory_usage(deep=True).sum())
    candidate = df.assign(
        Index=df["Index"].astype("category"),
        n=pd.to_numeric(df.n, downcast="unsigned" if dtype == "UInt64" else "integer"),
    )
    expected = int(total - candidate.memory_usage(deep=True).sum())
    assert result.memory_bytes == total
    assert result.potential_savings_bytes == expected > 0
    assert result.potential_savings_percent == round(100 * expected / total, 1)
    assert (
        sum(c["potential_savings_bytes"] for c in result.summary()["profiles"])
        == expected
    )
    pd.testing.assert_frame_equal(df, before)


def test_memory_suggestion_preserves_missing_representation():
    df = pd.DataFrame({"status": pd.Series(["a"] * 100 + [None, pd.NA], dtype=object)})
    assert ar.doctor(df).potential_savings_bytes == 0


def test_diagnostic_preview_keeps_key_protections():
    df = pd.DataFrame({"id": [" a", "a"], "email": ["bad", "bad"]})
    report = ar.doctor(df, key="id")
    assert not report.passed and report.preview(df).blocked
    with pytest.raises(ar.KeyConflict):
        report.preview(df).apply(df, confirm=True)
    assert df.iloc[0, 0] == " a"


def test_hostile_labels_and_code_roundtrip():
    label = "O'Reilly\n</summary><script>alert(1)</script>"
    df = pd.DataFrame(
        {
            label: [" PRIVATE ", "b", "c", "d", "e"],
            "email": ["invalid"] * 5,
            "n": [1, 2, 3, 4, 999],
        }
    )
    before = df.copy(deep=True)
    report = ar.doctor(df)
    html = report.to_html()
    assert "<script>" not in html and escape(label) in html
    assert "<details" in html and 'type="checkbox"' in html
    assert "PRIVATE" not in html + report.to_json() + repr(report)
    for item in report.findings:
        exec(item.code, {"ar": ar, "df": df, "pd": pd})
    pd.testing.assert_frame_equal(df, before)


@pytest.mark.parametrize(
    "bad", [None, [], pd.Series([1]), pd.DataFrame({"nested": [[1, 2]]})]
)
def test_reject_unsupported_frames(bad):
    with pytest.raises(TypeError):
        ar.doctor(bad)


def test_bad_column_names_or_key():
    with pytest.raises(KeyError):
        ar.doctor(pd.DataFrame({"name": ["a"]}), key="id")
    for frame in [pd.DataFrame([[1, 2]], columns=["x", "x"]), pd.DataFrame([[1]])]:
        with pytest.raises(ValueError):
            ar.doctor(frame)


def test_doctor_cli_text_html_json_and_exit_codes(tmp_path, capsys):
    path = tmp_path / "records.csv"
    path.write_text(
        "id,email,price\n001,bad,1\n1,team@example.org,2\nNA,,3\n4,bad,4\n4,bad,999\n",
        encoding="utf-8-sig",
    )
    args = ["doctor", str(path), "--key", "id"]
    assert cli.main(args) == 0
    assert "DATA DOCTOR" in capsys.readouterr().out
    assert cli.main([*args, "--json", "--fail-on-error"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert (
        data["outliers"] == 1
        and data["missing_values"] == 1
        and data["invalid_emails"] == 3
    )
    assert data["profiles"][0]["distinct"] == 4
    assert cli.main([*args, "--html"]) == 0
    page = capsys.readouterr().out.strip()
    assert page.startswith("<!doctype html>") and "team@example.org" not in page
    export = tmp_path / "doctor.html"
    assert cli.main([*args, "--html", str(export)]) == 0
    assert export.read_text("utf-8") == page
    assert cli.main([*args, "--html", str(path)]) == 2
    assert path.read_text("utf-8-sig").startswith("id,email,price")
    assert cli.main([*args, "--html", str(export)]) == 2
    assert export.read_text("utf-8") == page
    assert cli.main(["doctor", str(path), "--fail-on-error"]) == 0


@pytest.mark.parametrize("text", ["", "n,n\n1,2\n", "a,b\n1\n", 'a\n"unclosed\n'])
def test_doctor_malformed_csv(text, tmp_path, capsys):
    path = tmp_path / "bad.csv"
    path.write_text(text, encoding="utf-8")
    assert cli.main(["doctor", str(path), "--json"]) == 2
    output = capsys.readouterr()
    assert (
        not output.out
        and "arnio doctor" in output.err
        and "Traceback" not in output.err
    )
