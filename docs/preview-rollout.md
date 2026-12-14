# Arnio 2.2 evaluation plan

Start on 13 December 2026. The dates below are proposed review windows. Release timing depends on the evidence collected.

## 13–19 December · Check correctness and cost

- Exercise the original row mapping, nulls, Unicode, duplicate labels, mixed dtypes, key renames, stale plans and blocked edits. Check that confirmed results match ordinary cleaning for the same steps.
- Compare the same workloads in fresh processes. Keep the [raw trials and limitations](preview-benchmarks.md) with the benchmark. Repeat with a wider table and a high proportion of missing values before promising production capacity.
- Check all Python 3.10–3.13 jobs on Linux, Windows and macOS, the minimum and current pandas wheels, and the independent Palmer Penguins example. A silent value change, missed protected collision or incorrect removal blocks release.

## 20–26 December · Observe independent trials

Invite up to ten pandas users who maintain imports, validation jobs or notebooks. Start with a fixed synthetic example, then let them try their own data privately. Ask for consent to collect feedback. Keep customer data and identifying logs out of public issues. The [optional feedback form](../.github/ISSUE_TEMPLATE/preview_feedback.yml) lists questions for the trial. It will appear in the issue chooser only after reaching the default branch.

1. Run `python -m pip install .` in a fresh virtual environment from the checkout under evaluation. Record the commit, `python -m arnio info --json` and the sample size so a reviewer can reproduce the trial.
2. Predict the result on the four-ID browser example. Try to turn a blocked plan into a safe one. Explain the difference between an existing duplicate and a new collision.
3. Run `python examples/preview_penguins.py`. Explain why nine observations can be retained for a body-mass analysis.
4. Try a real workflow locally. Record time to a first useful result, whether the preview changed a decision and the first obstacle. Share only synthetic data and aggregate observations.
5. Ask whether the developer would use this in a second job. Check again two weeks later to measure actual reuse.

## 27 December–2 January · Prioritize evidence

- Review the most common points of confusion. Add targeted examples for each repeated issue. Start with identifiers, nulls, schema changes, deduplication and CI exit behavior.
- Compare the overhead of a preview against the review work it replaces. Identify cases better served by a simple pandas operation.
- Prioritize an integration only when at least two independent workflows need it. Evaluate keys and missing-value semantics on a small parity fixture before adding a dependency. Polars and DuckDB are candidates.

## 3–12 January · Decide whether to release

Proposed adoption targets are ten independent trials, five real integrations and three confirmed repeat users after two weeks. Count unique participants, distinguish stated intent from actual use and report the sample size. Record measured results separately. No outreach or tracking is enabled by this repository.

Review the results and open defects with maintainers. A release candidate needs clean project checks, verified installation, documented limitations, no known silent data-loss regression and an explicit release decision. Keep publication manual. Reassess whether a comparison or audit API solves issues observed during the trials before expanding the public surface.

---

[Arnio — Trust every DataFrame.](https://arniolib.vercel.app/) · [Documentation](https://arniolib.vercel.app/docs.html)
