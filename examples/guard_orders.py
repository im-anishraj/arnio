"""Run with python examples/guard_orders.py after installing Arnio 2.6."""

from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

import arnio as ar


def main() -> None:
    approved = pd.DataFrame(
        {
            "order_id": [101, 102, 103],
            "customer_id": ["AC7", "b2", "c3"],
            "amount": [8000, 5000, 2000],
        }
    )
    contract = ar.learn(
        approved,
        key="order_id",
        immutable=["customer_id"],
        impact="amount",
        drift=ar.DriftConfig(max_row_change=0.5),
    )
    with TemporaryDirectory() as directory:
        rules = Path(directory) / "orders.arnio.json"
        contract.save(rules)
        new_order = pd.DataFrame(
            {"order_id": [104], "customer_id": ["d4"], "amount": [5000]}
        )
        today = pd.concat([approved, new_order], ignore_index=True)
        accepted = ar.guard(today, rules, baseline=approved)
        accepted.show()
        assert accepted.passed and accepted.added == 1

        # A change of ownership can leave the count and sales total untouched.
        switched = today.assign(customer_id=today.customer_id.str.lower())
        assert switched.amount.sum() == today.amount.sum()
        result = switched.arnio.guard(rules, baseline=approved)
        result.show()
        assert result.blocked and result.changed == 1 and result.impact_total == 8000


if __name__ == "__main__":
    main()
