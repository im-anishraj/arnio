"""Behavioral contract for the optional text key guard."""

from itertools import product

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from arnio import KeyConflict, preview_keys
from arnio._guard import _scan


def test_report_first_merge_and_later_expansion_with_duplicate_labels():
    source = pd.DataFrame(
        {"id": [" A", "A", "a", "a", "b"], "amount": [1, 2, 3, 4, 5]},
        index=[7, 7, 7, 0, 0],
    )
    before = source.copy(deep=True)
    review = preview_keys(source, key="id", steps=["strip", "lower", "casefold"])
    assert review.existing_duplicates == ((2, 3),)
    assert [(e.step, e.operation, e.positions) for e in review.collisions] == [
        (1, "strip", (0, 1)),
        (2, "lower", (0, 1, 2, 3)),
    ]
    assert review.summary() == {
        "rows": 5,
        "changed": 2,
        "existing_duplicate_groups": 1,
        "collision_events": 2,
        "blocked": True,
    }
    with pytest.raises(KeyConflict, match="Step 1"):
        review.apply(source)
    assert_frame_equal(source, before)


@pytest.mark.parametrize(
    "ids,operations,step",
    [
        ([" AC7", "ac7"], ["strip", "lower"], 2),
        ([" AC7", "ac7"], ["lower", "strip"], 2),
        (["00123", "123"], ["unpad_digits"], 1),
        (["000", "0"], ["unpad_digits"], 1),
        (["Straße", "STRASSE"], ["lower", "casefold"], 2),
        (["ABC", "abc"], ["lower", "lower"], 1),
    ],
)
def test_two_records_merge_exactly_once(ids, operations, step):
    frame = pd.DataFrame({"id": ids})
    review = preview_keys(frame, key="id", steps=operations)
    assert len(review.collisions) == 1
    assert review.collisions[0].positions == (0, 1)
    assert review.collisions[0].step == step
    with pytest.raises(KeyConflict):
        review.apply(frame)
    assert frame.id.tolist() == ids


def test_existing_duplicates_are_not_new_and_are_never_dropped():
    frame = pd.DataFrame({"id": ["Z ", "Z ", "b"], "amount": [1, 2, 3]})
    review = preview_keys(frame, key="id", steps=["strip", "lower"])
    assert not review.blocked
    assert review.existing_duplicates == ((0, 1),)
    out = review.apply(frame)
    assert out.id.tolist() == ["z", "z", "b"]
    assert out.amount.tolist() == [1, 2, 3]
    assert frame.id.tolist() == ["Z ", "Z ", "b"]


@pytest.mark.parametrize("dtype", ["object", "string"])
def test_success_preserves_dtype_and_user_index(dtype):
    source = pd.DataFrame({"id": pd.Series([" X ", "y"], dtype=dtype), "other": [3, 4]})
    source.index = pd.MultiIndex.from_tuples([("A", 1), ("A", 1)])
    before = source.copy(deep=True)
    steps = ["strip", "lower"]
    review = preview_keys(source, key="id", steps=steps)
    steps.clear()
    out = review.apply(source)
    assert out.id.tolist() == ["x", "y"]
    assert out.id.dtype == source.id.dtype
    assert out.index.identical(source.index)
    assert out.other.tolist() == [3, 4]
    assert_frame_equal(source, before)
    assert_frame_equal(review.apply(source), out)


@pytest.mark.parametrize("what", ["key", "index", "order", "dtype"])
def test_stale_key_rejected(what):
    frame = pd.DataFrame({"id": pd.Series([" A", "B"], dtype=object)})
    review = preview_keys(frame, key="id", steps=["strip"])
    if what == "key":
        frame.loc[0, "id"] = "C"
    elif what == "index":
        frame.index = ["a", "b"]
    elif what == "order":
        frame = frame.iloc[::-1]
    else:
        frame["id"] = frame.id.astype("string")
    with pytest.raises(ValueError, match="changed"):
        review.apply(frame)


def test_other_columns_may_change_since_preview():
    frame = pd.DataFrame({"id": [" A"], "amount": [7]})
    review = preview_keys(frame, key="id", steps=["strip"])
    frame.loc[0, "amount"] = 15
    assert review.apply(frame).amount.tolist() == [15]


@pytest.mark.parametrize("invalid", [None, pd.NA, float("nan"), 15, b"id", True])
def test_refuse_non_text_values(invalid):
    frame = pd.DataFrame({"id": pd.Series(["ok", invalid], dtype=object)})
    with pytest.raises(TypeError, match="position 1"):
        preview_keys(frame, key="id", steps=["strip"])


@pytest.mark.parametrize("invalid", ["", " ", "\t"])
def test_refuse_blank_ids(invalid):
    with pytest.raises(ValueError, match="Blank"):
        preview_keys(pd.DataFrame({"id": [invalid]}), key="id", steps=["strip"])


@pytest.mark.parametrize("invalid", ["1.2", "x", "+7", " 5", "\uff10\uff11"])
def test_unpad_is_explicit_and_strict(invalid):
    with pytest.raises(ValueError, match="ASCII digits"):
        preview_keys(pd.DataFrame({"id": [invalid]}), key="id", steps=["unpad_digits"])


def test_unpad_does_not_round_large_identifiers():
    ids = ["0009007199254740993", "9007199254740992", "000"]
    frame = pd.DataFrame({"id": ids})
    out = preview_keys(frame, key="id", steps=["unpad_digits"]).apply(frame)
    assert out.id.tolist() == ["9007199254740993", "9007199254740992", "0"]


@pytest.mark.parametrize("steps", ["strip", None, ["uppercase"], [1]])
def test_unknown_edits_rejected_even_if_empty(steps):
    with pytest.raises((ValueError, TypeError)):
        preview_keys(pd.DataFrame({"id": []}), key="id", steps=steps)


def test_bad_key_or_column_shape():
    with pytest.raises(KeyError):
        preview_keys(pd.DataFrame({"name": ["a"]}), key="id", steps=[])
    with pytest.raises(ValueError, match="unique"):
        preview_keys(pd.DataFrame([["a", "b"]], columns=["id", "id"]), key="id", steps=[])
    with pytest.raises(TypeError, match="categorical"):
        preview_keys(pd.DataFrame({"id": pd.Categorical(["a"])}), key="id", steps=[])


def test_unchanged_empty_input_and_no_edits():
    for ids in ([], [" a", "a"]):
        frame = pd.DataFrame({"id": pd.Series(ids, dtype="string")})
        out = preview_keys(frame, key="id", steps=[]).apply(frame)
        assert out is not frame
        assert_frame_equal(frame, out)


def test_diagnostics_do_not_include_keys():
    raw = "PrivateCustomer123"
    frame = pd.DataFrame({"id": [raw, raw.lower()]})
    review = preview_keys(frame, key="id", steps=["lower"])
    with pytest.raises(KeyConflict) as exc:
        review.apply(frame)
    for item in (review, review.summary(), review.collisions, exc.value):
        assert raw.lower() not in repr(item).lower()


def test_exhaustive_small_domain_against_pairwise_reference():
    # The reference compares all pairs within each output value.
    alphabet = (" A", "A", "a", " a ", "B", "b")
    ops = {"strip": str.strip, "lower": str.lower, "casefold": str.casefold}
    for n in range(5):
        for values in product(alphabet, repeat=n):
            for plan in product(ops, repeat=3):
                current = values
                expected = []
                for step, operation in enumerate(plan, 1):
                    after = tuple(map(ops[operation], current))
                    for i in range(n):
                        if after[i] in after[:i]:
                            continue
                        group = tuple(j for j in range(n) if after[j] == after[i])
                        if any(current[x] != current[y] for x in group for y in group):
                            expected.append((step, operation, group))
                    current = after
                final, _, events = _scan(values, plan)
                assert final == current
                assert [(e.step, e.operation, e.positions) for e in events] == expected


def test_only_groups_that_change_are_reported_in_source_order():
    ids = ["A", "B", "b", "a", "B", "unchanged", "unchanged"]
    frame = pd.DataFrame({"id": ids})
    review = preview_keys(frame, key="id", steps=["lower", "strip"])
    assert review.existing_duplicates == ((1, 4), (5, 6))
    assert [e.positions for e in review.collisions] == [(0, 3), (1, 2, 4)]
    assert [e.step for e in review.collisions] == [1, 1]
