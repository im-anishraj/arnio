import arnio as ar
import pandas as pd

orders = pd.DataFrame({"id": [" Q7", "q7", "B2"], "amount": [25, 25, 10]})
steps = ["strip_whitespace", "normalize_case", "drop_duplicates"]
plan = ar.preview(orders, steps, key="id")
print(plan.report())
print(plan.removed_positions)  # (1,)
print(plan.collisions[0].positions)  # (0, 1)

# Keep the distinct IDs. Strip spaces without changing case.
safe = ar.preview(orders, ["strip_whitespace"], key="id")
cleaned_orders = safe.apply(orders)
