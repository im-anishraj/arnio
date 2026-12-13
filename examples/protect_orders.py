"""Catch a reassigned customer, test a safer join and compare two imports."""

import pandas as pd

import arnio as ar


def main() -> None:
    orders = pd.DataFrame(
        {
            "order": [101, 102, 103],
            "customer_id": ["AC7", "b2", "c3"],
            "amount": [8000, 5000, 2000],
        }
    )
    customers = pd.DataFrame(
        {
            "customer_id": ["AC7", "ac7", "b2", "c3"],
            "name": ["Asha", "Ravi", "Ira", "Dev"],
        }
    )
    plan = ar.preview_merge(
        orders,
        customers,
        on="customer_id",
        steps=["lower"],
        validate="m:1",
        protect=["amount"],
    )
    print(plan.report())
    assert plan.blocked and plan.expected_rows == 3
    assert plan.totals["amount"].reassigned == 8000
    (change,) = plan.reassignments
    print("Order", orders.iloc[change.left_position]["order"])
    print("Original customer", customers.iloc[change.before[0]]["name"])
    print("Proposed customer", customers.iloc[change.after[0]]["name"])

    # Preserve case. The unused customer record warrants review.
    safe = ar.preview_merge(
        orders, customers, on="customer_id", validate="m:1", protect=["amount"]
    )
    assert safe.unmatched_right == (1,) and not safe.unmatched_left
    merged = safe.apply(orders, customers, confirm=True)
    assert merged["name"].tolist() == ["Asha", "Ira", "Dev"]

    rules = ar.protect(
        ar.preserve_sum("amount"),
        ar.no_new_nulls("customer_id"),
        ar.preserve_unique("order"),
        ar.max_row_loss(0),
    )
    bad = ar.preview(orders, [("drop_columns", {"columns": ["amount"]})], protect=rules)
    assert bad.blocked and bad.violations[0].step == 1
    print(ar.inspect(orders, key="order").report())
    updated = orders.assign(amount=[8000, 5500, 2000])
    result = ar.diff(orders, updated, key="order")
    assert result.modified_positions == ((1, 1),)
    print(result.report())


if __name__ == "__main__":
    main()
