"""Measure preview cost on deterministic text keys. No network or real customer data."""

from __future__ import annotations

import platform
from statistics import median
from time import perf_counter

import pandas as pd

import arnio as ar


def measure(size: int) -> None:
    data = pd.DataFrame({"id": [f" ID{i:08d} " for i in range(size)]})
    data.iat[-1, 0] = "id00000000"
    expected = (ar.Collision(2, "lower", (0, size - 1)),)
    samples = []
    for run in range(4):
        start = perf_counter()
        plan = ar.preview_keys(data, key="id", steps=["strip", "lower"])
        elapsed = perf_counter() - start
        if plan.collisions != expected or plan.changed != size - 1:
            raise ValueError("Preview returned unexpected records")
        if run:
            samples.append(round(elapsed * 1000, 2))
        del plan
    print(f"rows={size} preview_ms={samples} median_ms={median(samples)}")


if __name__ == "__main__":
    print("Python", platform.python_version(), "pandas", pd.__version__)
    for count in (1_000, 100_000, 1_000_000):
        measure(count)
