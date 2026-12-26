"""Run with python demo.py. Press Enter between scenes. All orders are invented."""

import sys

import pandas as pd

import arnio as ar


def prompt(question: str) -> str:
    if sys.stdin is None or not sys.stdin.isatty():
        print(question)
        return ""
    try:
        return input(question).strip()
    except EOFError:
        print()
        return ""


def pause(question: str) -> None:
    prompt("\n" + question + "  [Enter] ")


def ask_amount() -> int:
    while True:
        answer = prompt("Order 101 kitne rupaye ka hai? [Enter = 8000] ")
        digits = answer.replace(",", "").replace("₹", "").strip() or "8000"
        if digits.isdecimal() and len(digits) <= 9 and int(digits) > 0:
            return int(digits)
        print("1 se 999999999 tak koi poora number likhiye.")


def main() -> None:
    print("ARNIO  /  Order 101 kiska hai?\n")
    amount = ask_amount()
    orders = pd.DataFrame(
        {
            "order": [101, 102, 103],
            "id": ["AC7", "ac7", "b2"],
            "amount": [amount, 5000, 2000],
        }
    )
    customers = pd.DataFrame(
        {
            "id": ["AC7", "ac7", "b2"],
            "name": ["Asha", "Ravi", "Ira"],
        }
    )

    print("\n1. Dukaan ka original record")
    original = orders.merge(customers, on="id", how="left", validate="m:1")
    print(original.to_string(index=False))
    print(f"Total  Rs. {original['amount'].sum():,}")
    pause("Sirf orders ki IDs lowercase kar dein toh kya hoga?")

    # Try the proposed change on a separate copy.
    trial = orders.assign(id=orders["id"].str.lower())
    joined = trial.merge(customers, on="id", how="left", validate="m:1")
    print("\n2. Pandas merge chal gaya")
    print(f"Matched  {joined['name'].notna().sum()}/{len(orders)}")
    print(f"Total    Rs. {joined['amount'].sum():,}")
    pause("Total same hai. Kya har order sahi customer ko mila?")

    print("\n3. Arnio se pehle hi check karte hain")
    plan = ar.preview_merge(
        orders,
        customers,
        on="id",
        how="left",
        validate="m:1",
        steps=["lower"],
        protect=["amount"],
    )
    print(plan.summary()["recommendation"])
    print(f"Customer badalne wale orders  {len(plan.reassignments)}")
    print(f"Un orders ki value           Rs. {plan.totals['amount'].reassigned:,}")
    for change in plan.reassignments:
        row = orders.iloc[change.left_position]
        before = customers.iloc[change.before[0]]
        after = customers.iloc[change.after[0]]
        print(
            f"Order {row['order']}    {before['name']} ({before['id']})"
            f" -> {after['name']} ({after['id']})"
        )
    assert joined["name"].tolist() == ["Ravi", "Ravi", "Ira"]
    assert plan.blocked and plan.totals["amount"].reassigned == amount
    pause("Ab IDs ki original spelling rakhein?")

    print("\n4. Lowercase hata diya")
    fixed = ar.preview_merge(
        orders,
        customers,
        on="id",
        how="left",
        validate="m:1",
        steps=[],
        protect=["amount"],
    )
    print(fixed.summary()["recommendation"])
    result = fixed.apply(orders, customers)
    print(result.to_string(index=False))
    print(f"Total  Rs. {result['amount'].sum():,}")
    print(f"Doosre customer ke naam gaye  Rs. {fixed.totals['amount'].reassigned:,}")
    pd.testing.assert_frame_equal(result, original)


if __name__ == "__main__":
    main()
