"""Offline, executable introduction to Data Doctor and protected joins."""

from __future__ import annotations

import json
import os
import sys

import pandas as pd

from arnio._doctor import doctor
from arnio._merge import preview_merge


def run_demo(*, as_json: bool, no_input: bool) -> None:
    """Show a real reassignment on fictional data, without files or network access."""
    orders = pd.DataFrame(
        {
            "order": [101, 102, 103],
            "customer_id": ["AC7", "b2", "c3"],
            "amount": [8000, 5000, 2000],
            "status": [" paid ", "paid", "pending"],
        }
    )
    customers = pd.DataFrame(
        {
            "customer_id": ["AC7", "ac7", "b2", "c3"],
            "name": ["Asha", "Ravi", "Ira", "Dev"],
        }
    )
    diagnosis = doctor(orders, key="order")
    cleaning = diagnosis.preview(orders)
    cleaned = cleaning.apply(orders, confirm=True)
    proposed = cleaned.assign(customer_id=cleaned["customer_id"].str.lower())
    joined = proposed.merge(customers, how="left", on="customer_id", validate="m:1")
    if not as_json:
        print("ARNIO DEMO  /  Three orders, one wrong customer")
        print("\n1  Check the orders with ar.doctor(orders, key='order')")
        print(diagnosis.report())
        print("\nWe previewed trimming the status column and applied it to a copy.")
        print("\n2  Lowercase the customer IDs on the orders")
        print("Customer IDs are case-sensitive. Asha owns AC7 and Ravi owns ac7.")
        print(
            f"Validated pandas join    {len(joined)} rows    Total {joined['amount'].sum():,}"
        )
        print(
            f"Original orders          {len(orders)} rows    Total {orders['amount'].sum():,}"
        )
        if (
            not no_input
            and not os.environ.get("CI")
            and all(s and s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr))
        ):
            try:
                answer = (
                    input("\nWould you trust the lowercased join? [y/N] ")
                    .strip()
                    .lower()
                )
            except (EOFError, KeyboardInterrupt):
                answer = ""
            if answer in ("y", "yes"):
                print("The totals look right. Now check who received each order.")
            elif answer in ("n", "no"):
                print("Good catch. A matching total can hide a reassignment.")

    risky = preview_merge(
        cleaned,
        customers,
        on="customer_id",
        steps=["lower"],
        validate="m:1",
        protect=["amount"],
    )
    safe = preview_merge(
        cleaned, customers, on="customer_id", validate="m:1", protect=["amount"]
    )
    correct = safe.apply(cleaned, customers, confirm=True)
    (change,) = risky.reassignments
    pos = change.left_position
    order = int(cleaned.iloc[pos]["order"])
    original = correct.iloc[pos]["name"]
    wrong = joined.iloc[pos]["name"]
    amount = int(risky.totals["amount"].reassigned)
    if as_json:
        print(
            json.dumps(
                {
                    "doctor": diagnosis.summary(),
                    "lowercase_join": {
                        "blocked": risky.blocked,
                        "rows": len(joined),
                        "total": int(joined["amount"].sum()),
                        "order": order,
                        "reassigned_amount": amount,
                        "customer": wrong,
                    },
                    "original_key_join": {
                        "blocked": safe.blocked,
                        "rows": len(correct),
                        "total": int(correct["amount"].sum()),
                        "order": order,
                        "customer": original,
                        "unused_customers": len(safe.unmatched_right),
                    },
                },
                allow_nan=False,
            )
        )
        return

    print("\n3  Preview the join before applying it")
    print("ar.preview_merge(orders, customers, on='customer_id', steps=['lower'],")
    print("                 validate='m:1', protect=['amount'])")
    print(
        f"{'BLOCKED' if risky.blocked else 'REVIEW'}  Order {order} moves from {original} to {wrong} ({amount:,})."
    )
    print(
        f"Original IDs keep order {order} with {original}. Total {correct['amount'].sum():,}."
    )
    print(f"Review {len(safe.unmatched_right)} unused customer record.")
    print("\nTry your own CSV with  arnio doctor orders.csv --key order")
