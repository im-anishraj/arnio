"""Parity tests for the optimized paths, including their fallback boundaries."""

from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

import arnio as ar


@pytest.mark.parametrize("dtype", ["string[python]", "object", "string[pyarrow]"])
@pytest.mark.parametrize("case", ["lower", "upper", "title"])
def test_repeated_text_keeps_backend_and_original_positions(dtype, case):
    if "arrow" in dtype:
        pytest.importorskip("pyarrow")
    # Distinct entries may become identical after the first edit.
    raw = [" ΑΣ ", "ß", "  ß ", " İ ", "\u2003hello\t", "", "Ada"]
    if dtype != "object":
        raw.append(None)
    frame = pd.DataFrame({"v": pd.Series(raw * 800, dtype=dtype), "qty": 42})
    frame.index = np.arange(len(frame)) // 2
    original = frame.copy()
    steps = [
        ("strip_whitespace", {"columns": ["v"]}),
        ("normalize_case", {"case": case, "columns": ["v"]}),
    ]
    expected = frame.copy()
    expected["v"] = getattr(frame.v.str.strip().str, case)()
    result = ar.Pipeline(steps).run(frame)
    pd.testing.assert_frame_equal(result, expected)
    pd.testing.assert_series_equal(ar.clean(frame, steps[:1]).v, frame.v.str.strip())
    pd.testing.assert_frame_equal(frame, original)
    result.iloc[0, 1] = 0
    pd.testing.assert_frame_equal(frame, original)


def test_unseen_mixed_objects_never_become_missing():
    data = pd.DataFrame({"v": pd.Series([" A "] * 8192, dtype=object)})
    special = [None, pd.NA, np.nan, 5, True, ["a"], b" b "]
    for pos, value in enumerate(special):
        data.iat[pos * 8 + 1, 0] = value
    cleaned = ar.clean(data, ["strip_whitespace", "normalize_case"])
    for pos, value in enumerate(special):
        assert cleaned.iat[pos * 8 + 1, 0] is value
    assert cleaned.iat[0, 0] == "a"


@pytest.mark.parametrize("case", ["lower", "upper"])
@pytest.mark.parametrize("exception", [None, "\u2003İßΣ\u00a0"])
def test_arrow_fused_text_checks_every_chunk_and_ascii_control(case, exception):
    pytest.importorskip("pyarrow")
    # Each ASCII byte occurs at both ends. A non-ASCII entry in the last
    # chunk must select Unicode semantics even when the sample misses it.
    raw = [f"{chr(i)}Ax{chr(i)}" for i in range(128)] * 512
    data = pd.concat(
        [pd.Series(part, dtype="string[pyarrow]") for part in (raw, [None, exception])],
        ignore_index=True,
    )
    frame = data.to_frame("text")
    frame.index = np.arange(len(frame)) // 3
    original = frame.copy()
    steps = ["strip_whitespace", ("normalize_case", {"case": case})]
    expected = getattr(frame.text.str.strip().str, case)()
    pd.testing.assert_series_equal(ar.clean(frame, steps).text, expected)
    pd.testing.assert_frame_equal(frame, original)


def test_object_vocabulary_can_exceed_the_cache():
    # Every sampled entry repeats. There are over 8192 distinct other entries.
    raw = [" X " if i % 16 == 0 else f" Code {i} " for i in range(16_384)]
    frame = pd.DataFrame({"v": pd.Series(raw, dtype=object)})
    result = ar.clean(frame, ["strip_whitespace", "normalize_case"])
    assert result.v.tolist() == [s.strip().lower() for s in raw]
    assert frame.v.tolist() == raw


def test_fusion_respects_step_selection_and_error_positions():
    data = pd.DataFrame({"a": [" A "], "b": [" B "]})
    different = [
        ("strip_whitespace", {"columns": ["a"]}),
        ("normalize_case", {"columns": ["b"]}),
    ]
    assert ar.clean(data, different).iloc[0].tolist() == ["A", " b "]
    steps = ["strip_whitespace", "normalize_case"]
    preview = ar.preview(data, steps)
    assert [step.cell_edits for step in preview.steps] == [2, 2]
    pd.testing.assert_frame_equal(preview.apply(data), ar.clean(data, steps))
    for prior, params in [
        (["strip_whitespace"], {"case": "bad"}),
        (steps, {"columns": ["missing"]}),
        (["strip_whitespace"], {"unknown": True}),
    ]:
        with pytest.raises(ar.PipelineError) as err:
            ar.clean(data, [*prior, ("normalize_case", params)])
        assert err.value.step_index == len(prior)
        assert err.value.step_name == "normalize_case"


@pytest.mark.parametrize("how", ["left", "right", "inner", "outer"])
@pytest.mark.parametrize(
    "dtype", ["int64", "uint64", "Int64", "string[python]", "string[pyarrow]"]
)
def test_typed_counts_match_scalar_reference(dtype, how):
    if "arrow" in dtype:
        pytest.importorskip("pyarrow")
    rng = np.random.default_rng(428)
    for n, m in [(0, 0), (7, 0), (0, 8), (17, 13), (141, 63)]:
        domain = [0, 1, 2, 9, 17]
        if dtype == "uint64":
            domain = [2**64 - 1 - i for i in domain]
        if dtype == "Int64":
            domain = [None, -5, 0, 6, 2**60]
        if dtype.startswith("string"):
            domain = [None, " a", "X", "x", "Y", ""]
        a = [domain[i] for i in rng.integers(0, len(domain), size=n)]
        b = [domain[i] for i in rng.integers(0, len(domain), size=m)]
        left = pd.DataFrame(
            {
                "id": pd.Series(a, dtype=dtype),
                "cost": pd.Series(
                    [None if i % 5 == 0 else i - 2 for i in range(n)], dtype="Int64"
                ),
            }
        )
        right = pd.DataFrame({"id": pd.Series(b, dtype=dtype)})
        left.index = np.arange(n) // 2
        opts = dict(on="id", how=how, validate="1:1", protect=["cost"], max_rows=n)
        plan = ar.preview_merge(left, right, **opts)
        # Use object strings to force the lossless scalar implementation.
        reference = ar.preview_merge(
            left.assign(
                id=left.id.map(lambda x: None if pd.isna(x) else str(x)).astype(object)
            ),
            right.assign(
                id=right.id.map(lambda x: None if pd.isna(x) else str(x)).astype(object)
            ),
            **opts,
        )
        assert plan.summary() == reference.summary()
        assert plan.totals == reference.totals
        assert plan.unmatched_left == reference.unmatched_left
        assert plan.unmatched_right == reference.unmatched_right
        assert plan.expected_rows == len(left.merge(right, how=how, on="id"))


@pytest.mark.parametrize("dtype", ["int64", "uint64", "Int64", "UInt64"])
def test_weighted_integer_sums_do_not_wrap(dtype):
    big = 2**64 - 2 if dtype.startswith(("u", "U")) else 2**63 - 2
    data = pd.DataFrame({"id": [0, 1], "cents": pd.Series([big, big + 1], dtype=dtype)})
    plan = ar.preview_merge(
        data, pd.DataFrame({"id": [0, 0, 1]}), on="id", protect=["cents"]
    )
    assert plan.totals["cents"].before == 2 * big + 1
    assert plan.totals["cents"].after == 3 * big + 1
    assert plan.blocked


def test_numeric_keys_with_noninteger_totals_and_edits():
    data = pd.DataFrame({"id": [0, 1], "cost": [Decimal("0.21"), Decimal("0.02")]})
    other = pd.DataFrame({"id": [0, 0]})
    plan = ar.preview_merge(data, other, on="id", protect=["cost"], how="inner")
    assert plan.totals["cost"].after == Decimal("0.42")
    with pytest.raises(ValueError, match="nonblank text"):
        ar.preview_merge(data, other, on="id", steps=["lower"])


def test_native_bounds_preserve_error_order_caps_and_nulls():
    data = pd.DataFrame(
        {"x": [-2.0, np.nan, np.inf, 1.25, 3.0, -np.inf]}, index=[3] * 6
    )
    rule = {"x": ar.Int(min=0, max=2, nullable=True)}
    assert [e.row_index for e in ar.validate(data, rule).issues] == [2, 5, 3, 0, 4]
    assert [e.row_index for e in ar.validate(data, rule, max_errors=2).issues] == [2, 5]
    assert not ar.validate(data, rule, max_errors=0).passed
    valid = pd.DataFrame({"x": [np.nan, 2.0, 1.0]})
    assert ar.validate(valid, {"x": ar.Float(min=1, max=2, nullable=True)}).passed
    assert not ar.validate(valid, {"x": ar.Float(nullable=False)}).passed
    assert not ar.validate(data, {"x": ar.Float(nullable=True)}).passed
    big = pd.DataFrame({"x": [2**53 + 1]})
    assert not ar.validate(big, {"x": ar.Int(max=2**53)}).passed


@pytest.mark.parametrize("dtype", ["int8", "int16", "int32", "int64"])
def test_sign_check_keeps_negative_values_out_of_zero_based_ranges(dtype):
    limits = np.iinfo(dtype)
    rule = {"x": ar.Int(min=0, max=limits.max, nullable=False)}
    frame = pd.DataFrame({"x": np.array([0, 1, limits.max], dtype=dtype)})
    assert ar.validate(frame, rule).passed
    for negative in (-1, limits.min):
        frame.iat[1, 0] = negative
        assert not ar.validate(frame, rule, max_errors=0).passed
        assert [i.row_index for i in ar.validate(frame, rule).issues] == [1]
        huge = {"x": ar.Int(min=0, max=2**65)}
        assert not ar.validate(frame, huge).passed


@pytest.mark.parametrize("dtype", ["float32", "float64"])
def test_numeric_acceptance_honors_other_constraints(dtype):
    data = pd.DataFrame({"x": np.array([1, 1, 2], dtype=dtype)})
    for field in (ar.Float(unique=True), ar.Float(allowed={1}), ar.Float(max=1.5)):
        assert not ar.validate(data, {"x": field}, max_errors=0).passed
    for missing in (np.nan, np.inf, -np.inf):
        data.iat[1, 0] = missing
        assert not ar.validate(data, {"x": ar.Float(nullable=False)}).passed
        assert ar.validate(data, {"x": ar.Float(nullable=True)}).passed == bool(
            np.isnan(missing)
        )


def test_dense_lookup_preserves_independent_storage_and_detects_external_writes():
    ids = np.array([1, 0, 1, 3], dtype="int64")
    source = pd.DataFrame({"id": ids, "cents": [1, 2, 3, 4]}, copy=False)
    lookup = pd.DataFrame({"id": [3, 1, 0], "qty": np.array([5, 7, 9], dtype="uint16")})
    plan = ar.preview_merge(source, lookup, on="id", validate="m:1", protect=["cents"])
    expected = source.merge(lookup, how="left", on="id")
    out = plan.apply(source, lookup)
    pd.testing.assert_frame_equal(out, expected)
    out.loc[0, "id"] = 3
    out.loc[1, "qty"] = 0
    pd.testing.assert_frame_equal(plan.apply(source, lookup), expected)
    assert ids.tolist() == [1, 0, 1, 3]
    ids[0] = 0
    with pytest.raises(ValueError, match="changed"):
        plan.apply(source, lookup)


@pytest.mark.parametrize("labels", [None, "string[python]"])
@pytest.mark.parametrize("dtype", ["int32", "int64", "uint64"])
def test_dense_integer_tables_keep_metadata_positions_and_values(dtype, labels):
    left = pd.DataFrame({"cents": [5, 8, 3], "id": [2, 0, 2]}, dtype=dtype)
    right = pd.DataFrame(
        {"first": [11, 22], "id": [0, 2], "last": [33, 44]}, dtype=dtype
    )
    if labels:
        left.columns = pd.Index(list(left), dtype=labels)
        right.columns = pd.Index(list(right), dtype=labels)
    left.index = [9, 9, 8]
    right.index = [6, 6]
    plan = ar.preview_merge(left, right, on="id", validate="m:1", protect=["cents"])
    expected = left.merge(right, how="left", on="id")
    result = plan.apply(left, right)
    pd.testing.assert_frame_equal(result, expected, check_exact=True)
    result.iloc[0, 0] = 0
    result.iloc[0, -1] = 1
    pd.testing.assert_frame_equal(plan.apply(left, right), expected, check_exact=True)
    with pytest.raises(ValueError, match="changed"):
        plan.apply(left.astype({"cents": "float64"}), right)


@pytest.mark.parametrize("start", [0, -200, 2**53 + 1, 2**64 - 12])
def test_verified_lookup_preserves_order_and_right_dtypes(start):
    dtype = "uint64" if start > 2**63 else "int64"
    left = pd.DataFrame(
        {
            "cost": [10, 20, 30, 40],
            "id": np.array([start + i for i in (1, 2, 1, 0)], dtype=dtype),
        },
        index=[5, 5, 2, 1],
    )
    right = pd.DataFrame(
        {
            "tier": pd.Categorical(["A", "C", "B"]),
            "id": np.array([start + i for i in (0, 2, 1)], dtype=dtype),
            "label": pd.array(["A", None, "B"], dtype="string"),
            "n": pd.array([1, 2, None], dtype="Int64"),
        },
        index=[9, 9, 8],
    )
    plan = ar.preview_merge(left, right, on="id", validate="m:1", protect=["cost"])
    expected = left.merge(right, on="id", how="left")
    result = plan.apply(left, right)
    pd.testing.assert_frame_equal(result, expected)
    result.loc[0, "cost"] = -1
    result.loc[0, "n"] = 111
    pd.testing.assert_frame_equal(plan.apply(left, right), expected)
    right.iloc[0, 2] = "changed"
    with pytest.raises(ValueError, match="changed"):
        plan.apply(left, right)


def test_lookup_fallback_handles_suffixes_and_unmatched_keys():
    left = pd.DataFrame({"id": [1, 1], "q": [2, 3]})
    for right in (
        pd.DataFrame({"id": [1], "q": [4]}),
        pd.DataFrame({"id": [2], "r": [4]}),
    ):
        plan = ar.preview_merge(left, right, on="id")
        pd.testing.assert_frame_equal(
            plan.apply(left, right, confirm=True),
            left.merge(right, how="left", on="id"),
        )


@pytest.mark.parametrize("dtype", ["uint8", "int32", "uint64"])
def test_compact_lookup_respects_unsorted_ids_and_gaps(dtype):
    left = pd.DataFrame({"id": np.array([3, 1, 3, 5], dtype=dtype)})
    right = pd.DataFrame(
        {"id": np.array([5, 1, 3, 0], dtype=dtype), "zone": ["b", "a", "c", "d"]}
    )
    plan = ar.preview_merge(left, right, on="id", validate="m:1")
    assert plan.unmatched_right == (3,)
    pd.testing.assert_frame_equal(
        plan.apply(left, right, confirm=True),
        left.merge(right, how="left", on="id"),
    )


@pytest.mark.parametrize("vocab", [[None], [" A ", "a", None, "", " ", "ß", "B"]])
def test_clean_and_deduplicate_repeated_text(vocab):
    n = len(vocab) * 4096
    frame = pd.DataFrame(
        {
            "s": pd.Series(vocab * 4096, dtype="string[python]"),
            "qty": np.arange(n) % 7,
            "tag": pd.Series([" ", None, "X", "x"] * (n // 4), dtype="string[python]"),
        }
    )
    frame.index = np.arange(n) // 2
    cleaned = frame.copy()
    for name in ("s", "tag"):
        cleaned[name] = cleaned[name].str.strip().str.lower()
    expected = cleaned.drop_duplicates(ignore_index=True)
    steps = ["strip_whitespace", "normalize_case", "drop_duplicates"]
    pd.testing.assert_frame_equal(ar.clean(frame, steps), expected)
    preview = ar.preview(frame, steps)
    assert preview.removed_positions == tuple(np.flatnonzero(cleaned.duplicated()))
    pd.testing.assert_frame_equal(preview.apply(frame, confirm=True), expected)


@pytest.mark.parametrize("offset", [0, -5, 2**60, 2**64 - 100])
def test_integer_row_encoding_is_exact_or_falls_back(offset):
    rng = np.random.default_rng(3)
    n = 8000
    dtype = "uint64" if offset > 2**63 else "int64"
    data = pd.DataFrame(
        {
            "a": np.asarray(
                [offset + int(i) for i in rng.integers(0, 80, n)], dtype=dtype
            ),
            "zero": np.zeros(n, dtype="uint8"),
            "b": rng.integers(0, 99, n, dtype="int16"),
        },
        index=np.arange(n) // 2,
    )
    expected = data.drop_duplicates().reset_index(drop=True)
    pd.testing.assert_frame_equal(ar.clean(data, ["drop_duplicates"]), expected)
    plan = ar.preview(data, ["drop_duplicates"])
    assert plan.removed_positions == tuple(np.flatnonzero(data.duplicated()))
    pd.testing.assert_frame_equal(plan.apply(data, confirm=True), expected)
