# Arnio architecture

Arnio 2.6 runs inside the Python process that calls it. A validation check, a diagnostic report, a change preview and a contract check answer different questions. You can use any one of them on its own.

[![Arnio's workflows and the result each one returns](../website/assets/arnio-architecture.svg)](../website/assets/arnio-architecture.svg)

## Entry points

- **Python** exposes the public functions and result types in [`arnio/__init__.py`](../arnio/__init__.py). The [pandas accessor](../arnio/integrations/_pandas_accessor.py) delegates calls such as `df.arnio.doctor()` to the corresponding Python function.
- **CSV commands** enter through [`cli.py`](../arnio/cli.py). [`_files.py`](../arnio/_files.py) rejects duplicate or blank headers and uneven row widths. Nonempty cells arrive as strings, preserving IDs such as `0017`. Empty cells become missing values. The command selects a check and handles output and exit codes.
- **Record inputs** use [adapters](../arnio/adapt/_detect.py) for operations such as validation and profiling. Those paths also accept a list of dictionaries or a column-oriented dictionary. Merge previews need two pandas DataFrames.

## Where each decision happens

| Task | Implementation | Behavior to verify |
| --- | --- | --- |
| Validate fields | [Schema](../arnio/schema/_schema.py) → [validation engine](../arnio/validate/_engine.py) → [result](../arnio/validate/_result.py) | [Validation](../tests/test_validate.py) collects issues. The [quality gate](../arnio/gates/_gate.py) raises on failure. |
| Diagnose a table | [Inspection](../arnio/_inspect.py) → [column diagnostics](../arnio/_diagnostics.py) → [Data Doctor](../arnio/_doctor.py) | [Doctor](../tests/test_doctor.py) suggests fixes while leaving the input unchanged. |
| Compare deliveries | [Key matching](../arnio/_matching.py) and [dataset diff](../arnio/_diff.py) | [Comparison tests](../tests/test_compare_inspect.py) cover added, removed and modified rows. |
| Preview cleaning | [Cleaning preview](../arnio/clean/_preview.py) and [protection rules](../arnio/_protection.py) | [Cleaning tests](../tests/test_cleaning_preview.py) check which step breaks a rule. |
| Preview identifier edits | [Key tracking](../arnio/_guard.py) | [Key tests](../tests/test_key_guard.py) cover collisions and changed keys or indexes. |
| Preview a join | [Merge forecast and application](../arnio/_merge.py) | [Merge tests](../tests/test_merge_protection.py) cover reassignment, row counts, totals and changed inputs. |
| Monitor a contract | [Contract](../arnio/_contract.py), [drift statistics](../arnio/_drift.py), [monitor](../arnio/_monitor.py) and [report](../arnio/_guard_report.py) | [Guard tests](../tests/test_guard.py) cover warnings, errors and baseline comparisons. |

The similarly named modules have different jobs. `_guard.py` protects individual identifier edits. The public `ar.learn` and `ar.guard` functions live in `_monitor.py`.

## Inside a protected merge

The [order example](../examples/protect_orders.py) joins three orders to four customers. Converting the order key `AC7` to `ac7` changes the customer from Asha to Ravi. Each order still has one match, and the total remains ₹15,000. Comparing the matched rows reveals that ₹8,000 would move to a different customer.

```mermaid
flowchart TD
    inputs["Orders + customers + policy"] --> preview["preview_merge · snapshot both inputs"]
    preview --> forecast["Count matches and compare key edits"]
    forecast --> policy{"Blocked?"}
    policy -->|Yes| stop["Revise the inputs or policy and preview again"]
    policy -->|No| review{"Review required?"}
    review -->|Yes| confirm["Inspect the changes and explicitly confirm"]
    review -->|No| apply["apply · recheck both inputs"]
    confirm --> apply
    apply -->|Changed| stop
    apply -->|Unchanged| join["Eligible lookup or pandas merge"]
    join --> verify{"Row count and protected totals match?"}
    verify -->|Yes| result["Return a new DataFrame"]
    verify -->|No| error["Raise ProtectionError"]
```

### Why preview and apply are separate

1. **Forecast.** Arnio counts matches before constructing the joined table. With compatible, unedited integer or pandas string keys it can use a specialized counting path. With edits it tracks how each left key changes its right-side matches. Input snapshots still use memory.
2. **Decide.** A reassignment blocks application. Removing the lowercase step keeps Asha’s order, but Ravi’s unused directory row requires review. Only the revised plan can proceed after confirmation. Setting `confirm=True` cannot override a block.
3. **Apply.** Both input frames must still match the preview. Eligible fully matched left joins can gather rows directly. Other supported joins use pandas merge. Arnio verifies the output row count and protected totals before returning the result.

The other previews have different boundaries. A cleaning preview evaluates steps on a copy and checks the source again before returning a copy of the reviewed result. A key preview rechecks just the key and index, then copies the current frame and updates the key.

## Guard across deliveries

Use `ar.learn(approved)` to create a contract from a trusted snapshot. Review and save it, then reuse it across deliveries. Learning a fresh contract on every run can hide the drift you meant to catch.

Guard compares the incoming frame with the contract's fields and configured limits. For immutable values, supply a key and a trusted baseline so Guard can compare corresponding records. The caller decides what to do with the report.

| Guard status | Meaning | CLI exit code | With `--fail-on-warning` |
| --- | --- | ---: | ---: |
| PASS | No findings | 0 | 0 |
| REVIEW | Warnings only | 0 | 1 |
| BLOCKED | At least one error | 1 | 1 |

## Reproduce the decisions

From a checkout with Arnio 2.6 and its dependencies installed, run the offline demo and the two examples.

```sh
python -m arnio demo --no-input
python examples/protect_orders.py
python examples/guard_orders.py
```

[Guard configuration](guard.md) · [Cleaning previews](cleaning-preview.md) · [Merge benchmarks and memory costs](performance.md)
