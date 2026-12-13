"""Dataset comparisons, safe reporting and file interfaces."""

import json

import pandas as pd
import pytest

import arnio as ar
from arnio import cli


def test_diff_aligns_by_key_and_keeps_positions_private():
    before = pd.DataFrame(
        {
            "id": ["a", "b", "c"],
            "amount": [10, 20, 30],
            "name": ["private", "secret", "private"],
            "gone": [1, 2, 3],
        },
        index=[2, 2, 3],
    )
    after = pd.DataFrame(
        {
            "id": ["b", "a", "d"],
            "amount": [20, 11, 15],
            "name": ["secret", None, "sensitive"],
            "new": [1, 1, 1],
        }
    )
    result = ar.diff(before, after, key="id")
    assert result.modified_positions == ((0, 1),)
    assert result.removed_positions == (2,) and result.added_positions == (2,)
    assert result.added_columns == ("new",) and result.removed_columns == ("gone",)
    assert result.columns[0].total_before is None
    assert result.columns[1].total_before == 60 and result.columns[1].total_after == 46
    assert result.columns[2].new_nulls == 1
    for output in (result.report(), result.to_json(), result.to_html(), repr(result)):
        assert (
            "sensitive" not in output
            and "secret" not in output
            and "private" not in output
        )
    assert json.loads(result.to_json())["modified"] == 1
    assert ar.diff(before, before.iloc[::-1, ::-1], key="id").is_identical


def test_diff_keeps_large_values_exact_and_detects_schema_only_changes():
    n = 2**53
    a = pd.DataFrame({"id": [n, n + 1], "v": pd.Series([True, None], dtype=object)})
    b = pd.DataFrame({"id": [n + 1, n], "v": pd.Series([None, 1], dtype=object)})
    assert ar.diff(a, b, key="id").modified_positions == ((0, 1),)
    c = a.astype({"id": "uint64"})
    change = ar.diff(a, c, key="id")
    assert change.columns[0].dtype_changed and not change.is_identical
    assert not change.modified_positions
    assert ar.diff(a.iloc[:0], a, key="id").added_positions == (0, 1)


def test_distribution_shift_counts_missing_values_and_hides_labels():
    a = pd.DataFrame({"id": [1, 2, 3, 4], "color": ["blue", "blue", "red", None]})
    b = a.assign(color=["red", "red", "blue", "blue"])
    result = ar.diff(a, b, key="id")
    assert result.columns[1].distribution_shift == 0.25
    assert result.columns[1].filled_nulls == 1
    assert "blue" not in result.to_json()
    assert ar.diff(a, a.iloc[:0], key="id").columns[1].distribution_shift is None


@pytest.mark.parametrize(
    "ids", [["a", "a"], ["a", None], [1, "1"], [" ", "b"], [2.5, 3.0]]
)
def test_diff_refuses_ambiguous_keys(ids):
    data = pd.DataFrame({"id": ids})
    with pytest.raises(ValueError):
        ar.diff(data, data, key="id")


def test_inspection_can_preview_and_block_a_suggested_edit():
    frame = pd.DataFrame({"id": [" A", "A", "C"], "cost": [7, 8, 9]})
    result = ar.inspect(frame, key="id")
    assert not result.passed and result.findings[0].severity == "error"
    assert result.findings[0].count == 2
    assert result.preview(frame).blocked
    assert frame.id.tolist() == [" A", "A", "C"]


def test_reports_escape_labels_and_hide_cell_values():
    name = "<script>alert('oops')</script>"
    df = pd.DataFrame({"id": [1, 2, 3], name: [" private ", "secret", None]})
    inspection = ar.inspect(df, key="id")
    assert inspection.preview(df).apply(df).iloc[0, 1] == "private"
    for html in (inspection.to_html(), ar.diff(df, df, key="id").to_html()):
        assert "<script>" not in html and "&lt;script&gt;" in html
        assert "private" not in html and "secret" not in html
    assert "private" not in inspection.to_json() and "<details>" in inspection.to_html()
    for finding in inspection.findings:
        compile(finding.code, "suggested_fix", "eval")


def test_inspection_key_duplicates_and_blank_rows():
    frame = pd.DataFrame(
        {"id": ["a", "a", None, " "], "value": [1, 2, 3, 4]}, index=[3, 3, 1, 1]
    )
    issues = {f.issue: f.count for f in ar.inspect(frame, key="id").findings}
    assert issues["Repeated key"] == 2 and issues["Missing or blank key"] == 2
    assert not ar.inspect(frame.head(0)).passed


def csv_file(tmp_path, data, name="sales 1.csv"):
    path = tmp_path / name
    path.write_text(data, encoding="utf-8-sig")
    return str(path)


def test_cli_file_roundtrip_and_no_data_loss(tmp_path, capsys):
    first = csv_file(tmp_path, "id,name\n001,private\n1,NA\nNA,yes\n")
    second = csv_file(tmp_path, "id,name\n001,private\n1,NA\nNA,\n", "after.csv")
    assert cli.main(["check", first, "--key", "id", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["passed"]
    assert (
        cli.main(["diff", first, second, "--key", "id", "--json", "--fail-on-change"])
        == 1
    )
    result = json.loads(capsys.readouterr().out)
    assert result["modified"] == 1 and result["columns"][1]["new_nulls"] == 1
    assert cli.main(["diff", second, first, "--key", "id", "--html"]) == 0
    assert "Dataset comparison" in capsys.readouterr().out
    output = tmp_path / "report.html"
    assert cli.main(["inspect", second, "--html", str(output)]) == 0
    assert "private" not in output.read_text(encoding="utf-8")
    assert cli.main(["inspect", first, "--html", first]) == 2
    assert "private" in (tmp_path / "sales 1.csv").read_text(encoding="utf-8-sig")


def test_schema_cli_uses_exact_typed_values(tmp_path, capsys):
    schema = ar.Schema(
        {
            "id": ar.String(nullable=False, unique=True),
            "amount": ar.Int(max=2**53, allowed={2**53}),
            "active": ar.Bool(),
            "score": ar.Float(min=0.2),
        }
    )
    path = tmp_path / "schema.json"
    path.write_text(ar.schema_to_json(schema), encoding="utf-8")
    for n, value, expected in [
        (2**53, "true", 0),
        (2**53 + 1, "0", 1),
        (2**53, "invalid", 1),
    ]:
        data = csv_file(tmp_path, f"id,amount,active,score\nSECRET,{n},{value},0.3\n")
        assert cli.main(["check", data, "--schema", str(path), "--json"]) == expected
        out = capsys.readouterr().out
        assert "SECRET" not in out and json.loads(out)["passed"] == (expected == 0)


@pytest.mark.parametrize(
    "data,code",
    [
        ("", 2),
        ("id,id\n1,2\n", 2),
        ("a,b\n1\n", 2),
        ("a\n1,2\n", 2),
        ('a\n"missing quote', 2),
        ("a\n", 1),
        ("a\n1\n1\n", 1),
        ("a\n1\n", 0),
    ],
)
def test_csv_validation_status(data, code, tmp_path, capsys):
    file = csv_file(tmp_path, data)
    assert cli.main(["check", file]) == code
    result = capsys.readouterr()
    assert bool(result.err) == (code == 2)
    assert "Traceback" not in result.err


def test_yaml_and_bad_schema_cli(tmp_path):
    data = csv_file(tmp_path, "x\n1\n")
    path = tmp_path / "fields.json"
    path.write_text('{"fields":[]}', encoding="utf-8")
    assert cli.main(["check", data, "--schema", str(path)]) == 2
    pytest.importorskip("yaml")
    path = tmp_path / "fields.yaml"
    path.write_text(
        ar.schema_to_yaml(ar.Schema({"x": ar.Int(min=2)})), encoding="utf-8"
    )
    assert cli.main(["check", data, "--schema", str(path)]) == 1
