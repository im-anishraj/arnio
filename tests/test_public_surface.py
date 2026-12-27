"""Retain the existing public API across additive releases."""

import runpy
from importlib.metadata import version
from pathlib import Path

import arnio as ar


def test_public_names_and_installed_metadata():
    existing = set(
        [
            "URL",
            "UUID",
            "AdapterError",
            "ArnioError",
            "Bool",
            "CleaningError",
            "CleaningPreview",
            "Collision",
            "ColumnProfile",
            "Date",
            "DateTime",
            "Email",
            "Field",
            "FieldDiff",
            "Float",
            "IPAddress",
            "Int",
            "Issue",
            "KeyConflict",
            "KeyPreview",
            "PhoneNumber",
            "Pipeline",
            "PipelineError",
            "ProfileReport",
            "Regex",
            "Schema",
            "SchemaDiff",
            "SchemaError",
            "StepPreview",
            "String",
            "ValidationError",
            "ValidationResult",
            "__version__",
            "check",
            "clean",
            "diff_schemas",
            "infer_schema",
            "list_steps",
            "preview",
            "preview_keys",
            "profile",
            "register_step",
            "schema_from_dict",
            "schema_from_json",
            "schema_from_yaml",
            "schema_to_dict",
            "schema_to_json",
            "schema_to_yaml",
            "suggest",
            "unregister_step",
            "validate",
        ]
    )
    added = set(
        [
            "ColumnDelta",
            "DatasetDiff",
            "Finding",
            "Inspection",
            "MatchChange",
            "MergePreview",
            "MergeTotal",
            "Protection",
            "ProtectionError",
            "Violation",
            "diff",
            "inspect",
            "max_row_loss",
            "no_new_nulls",
            "preserve_sum",
            "preserve_unique",
            "preview_merge",
            "protect",
        ]
    )
    names = set(ar.__all__)
    assert existing | added <= names
    assert len(names) == len(ar.__all__)
    assert all(hasattr(ar, name) for name in names)
    assert version("arnio") == ar.__version__
    assert Path(ar.__file__).with_name("py.typed").is_file()


def test_order_example():
    example = Path(__file__).resolve().parents[1] / "examples" / "protect_orders.py"
    runpy.run_path(str(example), run_name="__main__")


def test_model_input_example(capsys):
    example = Path(__file__).resolve().parents[1] / "examples" / "audit_model_inputs.py"
    runpy.run_path(str(example), run_name="__main__")
    assert capsys.readouterr().out.splitlines() == [
        "Test rows with a known order ID = 0/3",
        "Test rows with a known customer ID = 1/3",
        "Missing ratings (all) = 25% -> 25%  PASS",
        "Missing ratings (app) = 0% -> 50%  REVIEW",
        "Missing ratings (web) = 50% -> 0%  PASS",
    ]
