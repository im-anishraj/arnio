"""Agreement between scalar validators, vectorized rules and saved schemas."""

import sys
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

import arnio as ar


@pytest.mark.parametrize("field", [ar.Int, ar.Float])
@pytest.mark.parametrize(
    "dtype,bits", [("float32", 24), ("Float32", 24), ("float64", 53), ("Float64", 53)]
)
def test_float_column_compares_exact_integer_bounds(field, dtype, bits):
    n = 2**bits
    f = pd.DataFrame({"x": pd.Series([n, n + 2], dtype=dtype)})
    for rule, bad in [(field(min=n + 1), 0), (field(max=n + 1), 1)]:
        assert rule.validate_value(float(f.iat[bad, 0])) is not None
        r = ar.validate(f, {"x": rule})
        assert [i.row_index for i in r.issues] == [bad]


@pytest.mark.parametrize("dtype", ["object", "int64", "Int64", "uint64"])
def test_integer_column_compares_exact_float_bounds(dtype):
    n = 2**53
    f = pd.DataFrame({"x": pd.Series([n, n + 1], dtype=dtype)})
    for cls in (ar.Int, ar.Float):
        r = ar.validate(f, {"x": cls(max=float(n))})
        assert [i.row_index for i in r.issues if i.severity == "error"] == [1]


@pytest.mark.parametrize("dtype", ["int64", "Int64", "uint64"])
def test_allowed_values_distinguish_adjacent_integers(dtype):
    n = 2**53
    rule = ar.Int(allowed={float(n)})
    for value, expected in [(n, True), (n + 1, False)]:
        frame = pd.DataFrame({"x": pd.Series([value], dtype=dtype)})
        assert ar.validate(frame, {"x": rule}).passed is expected


@pytest.mark.parametrize("x", [2**53 + 1, np.int64(2**53 + 1), np.uint64(2**63 + 1)])
def test_float_validator_preserves_exact_integers(x):
    assert ar.Float(max=int(x) - 1).validate_value(x) is not None
    assert ar.Float(max=int(x)).validate_value(x) is None


@pytest.mark.parametrize(
    "value", [str(2**53 + 1), b"9007199254740993", Decimal("9007199254740992.5")]
)
def test_float_bound_preserves_large_exact_numeric_input(value):
    assert ar.Float(max=2**53).validate_value(value) is not None
    assert ar.Float(max=2**53 + 1).validate_value(value) is None


def test_arrow_backed_numeric_bounds():
    pytest.importorskip("pyarrow")
    for dtype, bits in [("float[pyarrow]", 24), ("double[pyarrow]", 53)]:
        n = 2**bits
        values = pd.Series([float(n), None, float(n + 2), 1.5], dtype=dtype)
        f = pd.DataFrame({"x": values})
        r = ar.validate(f, {"x": ar.Int(min=n + 1)})
        assert sorted(i.row_index for i in r.issues if i.severity == "error") == [0, 3]
    n = 2**63
    f = pd.DataFrame({"x": pd.Series([n, n + 1], dtype="uint64[pyarrow]")})
    for cls in (ar.Int, ar.Float):
        r = ar.validate(f, {"x": cls(min=n + 1)})
        assert [i.row_index for i in r.issues if i.severity == "error"] == [0]


def test_nullable_booleans_use_the_same_rules_as_python_booleans():
    f = pd.DataFrame({"x": pd.array([True, False, None], dtype="boolean")})
    assert ar.validate(f, {"x": ar.Bool()}).passed
    assert ar.Bool().validate_value(np.bool_(True)) is None
    assert not ar.validate(f, {"x": ar.Bool(nullable=False)})
    assert ar.Bool().validate_value("False") is not None


@pytest.mark.parametrize("text", ["-------", "       ", "+( )-..."])
def test_phone_requires_digits_in_both_paths(text):
    field = ar.PhoneNumber()
    assert field.validate_value(text)
    r = ar.validate({"x": [text, "+1-234-567-8900", "1234567"]}, {"x": field})
    assert [i.row_index for i in r.issues] == [0]


@pytest.mark.parametrize("options", [{"strict": True}, {"allow_extra": False}])
def test_schema_diff_exposes_policy_changes_without_inventing_fields(options):
    fields = {"x": ar.Int()}
    a, b = ar.Schema(fields), ar.Schema(fields, **options)
    assert a != b
    for left, right in [(a, b), (b, a)]:
        diff = ar.diff_schemas(left, right)
        assert diff and not diff.is_identical and not diff.changes
        assert diff.policy_changes and "allow_extra" in repr(diff)
        assert ("strict" in repr(diff)) == ("strict" in options)
        restored = ar.schema_from_json(ar.schema_to_json(left))
        assert left == restored and not ar.diff_schemas(left, restored)


def test_base_field_round_trip_preserves_rules():
    schema = ar.Schema({"x": ar.Field(nullable=False, allowed={1, 2})})
    restored = ar.schema_from_json(ar.schema_to_json(schema))
    assert schema == restored
    assert ar.validate({"x": [1]}, restored)
    assert not ar.validate({"x": [3]}, restored)


def test_optional_yaml_dependency_has_an_installation_hint(monkeypatch):
    monkeypatch.setitem(sys.modules, "yaml", None)
    schema = ar.Schema({"x": ar.Field()})
    for call in (
        lambda: ar.schema_to_yaml(schema),
        lambda: ar.schema_from_yaml("{}"),
        ar.Pipeline([]).to_yaml,
        lambda: ar.Pipeline.from_yaml("{}"),
    ):
        with pytest.raises(ImportError, match=r"arnio\[yaml\]"):
            call()
