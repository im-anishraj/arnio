"""Eight comparisons using fictional orders. Run with Python 3.10+ and arnio==2.6.0."""

# %% Setup
import pandas as pd

import arnio as ar

if not hasattr(ar, "guard"):
    raise SystemExit(
        "Use the same interpreter to run python -m pip install arnio==2.6.0"
    )

amount = 8000  # Change the value of order 101 and run again.
if not isinstance(amount, int) or not 0 < amount < 10**9:
    raise ValueError("Choose a whole number from 1 to 999,999,999.")
orders = pd.DataFrame(
    {
        "order": [101, 102, 103],
        "customer_id": ["AC7", "ac7", "b2"],
        "amount": [amount, 5000, 2000],
    }
)
customers = pd.DataFrame(
    {
        "customer_id": ["AC7", "ac7", "b2"],
        "name": ["Asha", "Ravi", "Ira"],
    }
)

# The approved orders stay separate from the deliberately messy imports.
delivery = orders.assign(email=["asha@example.org", None, "ira@example.org"])
messy = delivery.assign(status=[" paid ", "paid", "paid"])
messy.loc[0, "email"] = "invalid-email"
raw = pd.concat([messy, messy.tail(1)], ignore_index=True)

print("pandas", pd.__version__, "| Arnio", ar.__version__, "| Amounts in INR")
print(orders.to_string(index=False))
print(customers.to_string(index=False))
print("Incoming file with mistakes")
print(raw.to_string(index=False))

# %% 1. Data manipulation
print("\n1. Data manipulation")
sales = orders.assign(city=["Delhi", "Pune", "Delhi"])
# pandas
renamed_pd = sales.rename(columns={"amount": "INR"})
by_city = renamed_pd.groupby("city")["INR"].sum()
print(by_city)
# Arnio
renamed_ar = ar.clean(sales, [("rename_columns", {"mapping": {"amount": "INR"}})])
print(renamed_ar.to_string(index=False))
# Check
pd.testing.assert_frame_equal(renamed_pd, renamed_ar)
print("Both renamed the column. pandas grouped sales by city.")

# %% 2. Data cleaning
print("\n2. Data cleaning")
# pandas
clean_pd = raw.assign(status=raw["status"].str.strip())
clean_pd = clean_pd.drop_duplicates(ignore_index=True)
print(clean_pd["status"].tolist())
# Arnio
clean_ar = ar.clean(
    raw,
    [
        ("strip_whitespace", {"columns": ["status"]}),
        "drop_duplicates",
    ],
)
print(clean_ar["status"].tolist())
# Check
pd.testing.assert_frame_equal(clean_pd, clean_ar)
assert len(clean_ar) == 3 and clean_ar["status"].eq("paid").all()
print(f"Both trimmed the status and kept {len(clean_ar)} of {len(raw)} rows.")

# %% 3. Duplicate detection
print("\n3. Duplicate detection")
# pandas
extra = int(raw.duplicated().sum())
repeated = raw.duplicated("order", keep=False)
print("Extra copies:", extra)
print(raw.loc[repeated, ["order", "amount"]])
# Arnio
counts = ar.doctor(raw, key="order").summary()
print("Extra copies:", counts["duplicate_rows"])
for item in counts["findings"]:
    if item["issue"] == "Repeated key":
        print("Rows sharing an order ID:", item["count"])
# Check
assert counts["duplicate_rows"] == extra == 1
assert any(
    item["issue"] == "Repeated key" and item["count"] == int(repeated.sum()) == 2
    for item in counts["findings"]
)
print("Order 103 appears twice. That is one extra copy.")

# %% 4. Automatic diagnostic report
print("\n4. Automatic diagnostic report")
# pandas
emails = raw["email"].dropna()
valid = emails.str.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+")
checks = {
    "duplicate_rows": int(raw.duplicated().sum()),
    "missing_values": int(raw.isna().sum().sum()),
    "invalid_emails": int((~valid).sum()),
}
print(checks)
# Arnio
diagnosis = ar.doctor(raw, key="order")
diagnosis.show()
# Check
summary = diagnosis.summary()
assert all(summary[name] == count for name, count in checks.items())
print("Both found one extra row, one missing cell and one malformed email.")

# %% 5. Cleaning impact preview
print("\n5. Cleaning impact preview")
print(delivery.to_string(index=False))
# pandas
candidate = delivery.dropna()
removed_pd = delivery.loc[~delivery.index.isin(candidate.index), "order"]
print("Orders that would disappear:", removed_pd.tolist())
# Arnio
preview = ar.preview(delivery, ["drop_nulls"])
removed_ar = delivery.iloc[list(preview.removed_positions)]
print("Orders that would disappear:", removed_ar["order"].tolist())
print(preview.summary()["recommendation"])
# Check
assert removed_pd.tolist() == removed_ar["order"].tolist() == [102]
assert preview.requires_review and not preview.blocked
confirmed = preview.apply(delivery, confirm=True)
pd.testing.assert_frame_equal(candidate.reset_index(drop=True), confirmed)
print("Order 102 has a payment. Only its optional email is missing.")

# %% 6. Payment total protection
print("\n6. Payment total protection")
required = ["order", "customer_id", "amount"]
# pandas
candidate = delivery.dropna()
before = int(delivery["amount"].sum())
after = int(candidate["amount"].sum())
print(f"INR {before:,} would become INR {after:,}.")
if before != after:
    print("Stop. The payment total would change.")
    candidate = delivery.dropna(subset=required)
if candidate["amount"].sum() != before:
    raise ValueError("The revised total still differs.")
# Arnio
rules = [ar.preserve_sum("amount")]
protected = ar.preview(delivery, ["drop_nulls"], protect=rules)
print(protected.summary()["recommendation"])
try:
    protected.apply(delivery, confirm=True)
except ar.ProtectionError:
    print("Confirmation cannot override the total rule.")
else:
    raise AssertionError("The unsafe plan should have been blocked.")

revised = ar.preview(delivery, [("drop_nulls", {"columns": required})], protect=rules)
print(revised.summary()["recommendation"])
kept = revised.apply(delivery)
# Check
pd.testing.assert_frame_equal(candidate, kept)
assert protected.blocked and before - after == 5000
print(f"Both keep order 102 and preserve INR {kept['amount'].sum():,}.")

# %% 7. Customer reassignment detection
print("\n7. Customer reassignment detection")


# pandas
def match(frame):
    joined = frame.merge(customers, on="customer_id", how="left", validate="m:1")
    if not joined["order"].is_unique:
        raise ValueError("Expected one row per order")
    return joined.set_index("order")


original = match(orders)
trial = orders.assign(customer_id=orders["customer_id"].str.lower())
proposed = match(trial)
moved = original["name"] != proposed["name"]
affected = int(original.loc[moved, "amount"].sum())
print("Same sales total:", original["amount"].sum() == proposed["amount"].sum())
print(
    f"Both totals in INR: {original['amount'].sum():,} and {proposed['amount'].sum():,}"
)
print("Changed order numbers:", original.index[moved].tolist())
print(f"Reassigned value: INR {affected:,}")
# Arnio
plan = ar.preview_merge(
    orders,
    customers,
    on="customer_id",
    how="left",
    steps=["lower"],
    validate="m:1",
    protect=["amount"],
)
print(plan.summary()["recommendation"])
print(f"Reassigned value: INR {plan.totals['amount'].reassigned:,}")
# Check
positions = [change.left_position for change in plan.reassignments]
assert (
    orders.iloc[positions]["order"].tolist() == original.index[moved].tolist() == [101]
)
assert plan.blocked and plan.totals["amount"].reassigned == affected == amount
assert original["amount"].sum() == proposed["amount"].sum()
print(f"Order 101 goes from {original.at[101, 'name']} to {proposed.at[101, 'name']}.")

# %% 8. Reusable data contracts
print("\n8. Reusable data contracts")
approved = orders.copy()
batches = {
    "Reordered rows": approved.iloc[::-1],
    "Changed owner": approved.assign(customer_id=["ac7", "ac7", "b2"]),
}


# pandas
def check_owner(batch, baseline):
    old = baseline.set_index("order")
    new = batch.set_index("order")
    if not old.index.is_unique or not new.index.is_unique:
        raise ValueError("Expected one row per order")
    aligned = new.reindex(old.index)
    if aligned["customer_id"].isna().any():
        raise ValueError("Missing order or customer")
    changed = old["customer_id"] != aligned["customer_id"]
    return int(changed.sum()), int(old.loc[changed, "amount"].sum())


manual = {}
for label, batch in batches.items():
    manual[label] = check_owner(batch, approved)
    print(label, "(changes, INR)", manual[label])
# Arnio
contract = ar.learn(approved, key="order", immutable=["customer_id"], impact="amount")
saved = contract.to_json()
policy = ar.DataContract.from_json(saved)
reports = {}
for label, batch in batches.items():
    report = ar.guard(batch, policy, baseline=approved)
    reports[label] = report
    print(label, report.status, f"INR {report.impact_total:,}")
# Check
for label, report in reports.items():
    assert (report.changed, report.impact_total) == manual[label]
assert not reports["Reordered rows"].blocked
assert reports["Changed owner"].blocked
print("One policy checked both deliveries against the same approved orders.")
