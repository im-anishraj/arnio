"""A hidden column contributes only to full-row duplicate detection."""

from typing import get_type_hints

import pandas as pd
import pytest

import arnio as ar
from arnio.adapt._pandas import PandasAdapter


def test_updated_public_signatures_can_be_inspected_at_runtime():
    accessor = pd.DataFrame().arnio
    for fn in (ar.profile, ar.suggest, accessor.profile, accessor.suggest):
        assert "exclude_columns" in get_type_hints(fn)
    for fn in (ar.preview_merge, accessor.preview_merge):
        assert "on" in get_type_hints(fn)


@pytest.mark.parametrize("kind", ["frame", "records", "columns"])
def test_hidden_columns_do_not_reach_profiles_scores_or_suggestions(kind):
    frame = pd.DataFrame(
        {
            "name": ["A", "B", "C"],
            "private_id": [None, "SECRET-2996", None],
            "city": ["", "York", "London"],
            "private_notes": [None, None, None],
        }
    )
    data = (
        frame
        if kind == "frame"
        else frame.to_dict("records" if kind == "records" else "list")
    )
    hidden = ["private_id", "private_notes"]
    report = ar.profile(data, exclude_columns=hidden)
    assert list(report.columns) == ["name", "city"]
    assert report.row_count == 3 and report.column_count == 2
    assert report.to_dict() == ar.profile(frame[["name", "city"]]).to_dict()
    assert ar.suggest(data, exclude_columns=tuple(hidden)) == report.suggestions
    assert report.suggestions and report.suggestions[0]["params"] == {
        "columns": ["city"]
    }
    for output in (
        report.columns,
        report.to_dict(),
        report.to_json(),
        report.to_html(),
        report._repr_html_(),
        report.to_markdown(),
        report.suggestions,
        repr(report),
    ):
        for secret in [*hidden, "SECRET-2996"]:
            assert secret not in str(output)


@pytest.mark.parametrize("duplicate", [False, True])
def test_accessor_uses_full_row_duplicates_and_visible_column_scores(duplicate):
    frame = pd.DataFrame({"id": [1, 1 if duplicate else 2, 3], "cost": [2, 2, 4]})
    saved = frame.copy()
    report = frame.arnio.profile(exclude_columns=["id"])
    assert report.duplicate_count == int(duplicate)
    assert report.quality_score == (93.3 if duplicate else 100.0)
    steps = frame.arnio.suggest(exclude_columns=["id"])
    assert steps == report.suggestions
    assert any(s["step"] == "drop_duplicates" for s in steps) == duplicate
    pd.testing.assert_frame_equal(frame, saved)


def test_exclusion_happens_before_collecting_metrics(monkeypatch):
    frame = pd.DataFrame({"id": [1, 2], "hidden": ["a", "b"]})
    original = PandasAdapter.column_dtype

    def checked(adapter, column):
        assert column == "id"
        return original(adapter, column)

    monkeypatch.setattr(PandasAdapter, "column_dtype", checked)
    ar.profile(frame, exclude_columns=["hidden"])
    ar.suggest(frame, exclude_columns=["hidden"])


@pytest.mark.parametrize("fn", [ar.profile, ar.suggest])
@pytest.mark.parametrize(
    "excluded,exc",
    [
        ("id", TypeError),
        (b"id", TypeError),
        ({"id"}, TypeError),
        (["id", 2], TypeError),
        (["typo"], ValueError),
        (["id", "cost"], ValueError),
    ],
)
def test_invalid_exclusion_fails_explicitly(fn, excluded, exc):
    with pytest.raises(exc, match="exclude_columns"):
        fn({"id": [1], "cost": [2]}, exclude_columns=excluded)


def test_defaults_and_empty_exclusions_preserve_behavior():
    for frame in (pd.DataFrame(), pd.DataFrame({"name": ["", "A"], "id": [1, 2]})):
        for excluded in (None, [], ()):
            assert (
                ar.profile(frame, exclude_columns=excluded).to_dict()
                == ar.profile(frame).to_dict()
            )
            assert ar.suggest(frame, exclude_columns=excluded) == ar.suggest(frame)
