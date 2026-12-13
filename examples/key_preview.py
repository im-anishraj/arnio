"""Run after installing the V2 development branch."""

import pandas as pd

import arnio as ar

customers = pd.DataFrame(
    {"customer_id": [" AC7", "ac7", "B2", "B2"], "balance": [5000, 8000, 10, 11]},
    index=[8, 8, 9, 10],
)
plan = ar.preview_keys(customers, key="customer_id", steps=["strip", "lower"])
print(plan.summary())
assert plan.existing_duplicates == ((2, 3),)
assert plan.collisions == (ar.Collision(2, "lower", (0, 1)),)
try:
    plan.apply(customers)
except ar.KeyConflict as error:
    print(error)
else:
    raise AssertionError("A newly colliding ID must block the edit")

safe = ar.preview_keys(customers, key="customer_id", steps=["strip"])
clean = safe.apply(customers)
assert clean["customer_id"].tolist() == ["AC7", "ac7", "B2", "B2"]
assert clean.index.identical(customers.index)
assert customers.iloc[0, 0] == " AC7"
