"""Two small checks to run before trusting a model evaluation. No files needed."""

import pandas as pd

import arnio as ar


def check_split() -> None:
    """The model should generalize to customers it has never seen."""
    train = pd.DataFrame({"order": [1, 2, 3], "customer": ["A", "B", "C"]})
    test = pd.DataFrame({"order": [4, 5, 6], "customer": ["C", "D", "E"]})

    # For this experiment, even one matching customer warrants investigation.
    for key in ("order", "customer"):
        preview = ar.preview_merge(test, train, on=key, how="inner")
        seen = preview.coverage["left"]["matched"]
        print(f"Test rows with a known {key} ID = {seen}/{len(test)}")


def check_missing_ratings() -> None:
    """A recovery on the web can hide a regression in the app."""
    approved = pd.DataFrame(
        {"source": ["app", "app", "web", "web"], "rating": [5, 4, 5, None]}
    )
    incoming = approved.assign(rating=[5, None, 5, 4])
    limits = ar.DriftConfig(
        max_null_increase=0.25, max_mean_change=None, max_distribution_shift=None
    )

    # Each comparison uses its own reference, learned only from approved rows.
    for source in ("all", "app", "web"):
        before, after = approved, incoming
        if source != "all":
            before = approved.loc[approved["source"] == source]
            after = incoming.loc[incoming["source"] == source]
        contract = ar.learn(before, drift=limits)
        report = ar.guard(after, contract)
        old = before["rating"].isna().mean()
        new = after["rating"].isna().mean()
        print(f"Missing ratings ({source}) = {old:.0%} -> {new:.0%}  {report.status}")


if __name__ == "__main__":
    check_split()
    check_missing_ratings()
