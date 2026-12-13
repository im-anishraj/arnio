"""Compare blanket and targeted null removal using public Palmer Penguins data.

Run with python examples/preview_penguins.py [path/to/penguins.csv].
Data and citation details are in docs/cleaning-preview.md.
"""

from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

import pandas as pd
from pandas.testing import assert_frame_equal

import arnio as ar

URL = (
    "https://raw.githubusercontent.com/allisonhorst/palmerpenguins/"
    "8957207b78d6ccd1b4654a9dd9c9041b657478ab/inst/extdata/penguins.csv"
)
SHA256 = "f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93"


def load_data(path: Path | None) -> pd.DataFrame:
    if path is None:
        with urlopen(URL, timeout=30) as response:
            content = response.read(100_000)
    else:
        content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != SHA256:
        raise ValueError("Use the pinned Palmer Penguins CSV, saved without reformatting")
    return pd.read_csv(BytesIO(content), dtype="string", keep_default_na=False)


def compare(frame: pd.DataFrame) -> None:
    before = frame.copy(deep=True)
    # The CSV explicitly encodes missing values as NA. Retain those tokens
    # until the preview so it can show the affected source positions.
    missing = ("standardize_missing", {"tokens": {"NA"}})
    all_columns = ar.preview(frame, [missing, "drop_nulls"])
    target = ar.preview(frame, [
        missing,
        ("drop_nulls", {"columns": ["body_mass_g"]}),
        ("cast_column", {"column": "body_mass_g", "dtype": "int64"}),
    ])
    preserved = sorted(set(all_columns.removed_positions) - set(target.removed_positions))
    print("Blanket removal:", len(all_columns.removed_positions))
    print("Mass-only removal:", target.removed_positions)
    print("Additional usable observations:", len(preserved))
    print(target.report())

    # Derive the reference from the original CSV independently of Arnio.
    expected = frame.mask(frame.eq("NA")).dropna(subset=["body_mass_g"]).reset_index(drop=True)
    expected["body_mass_g"] = expected["body_mass_g"].astype("int64")
    assert len(frame) == 344 and len(all_columns.removed_positions) == 11
    assert target.removed_positions == (3, 271)
    assert target.steps[0].cell_edits == 19
    assert len(preserved) == 9 and target.requires_review and not target.blocked
    assert_frame_equal(frame, before)
    cleaned = target.apply(frame, confirm=True)
    assert_frame_equal(cleaned, expected)
    assert_frame_equal(frame, before)
    print("Verified 342 retained records against pandas. Input unchanged.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, nargs="?")
    compare(load_data(parser.parse_args().csv))
