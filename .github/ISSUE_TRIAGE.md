# Issue Triage Guide

This document explains how Arnio maintainers triage incoming issues. It defines each label category, provides real-world examples, and outlines the standard triage workflow. Contributors are also welcome to read this to understand how their issues get categorized.

---

## Why Triage?

Every issue that lands in our backlog gets categorized along key dimensions:

1. **Priority** — how urgent it is
2. **Difficulty** — how much expertise it needs
3. **Size** — how much effort it'll take
4. **Status** — where it sits in the workflow
5. **Type** — what kind of change it is
6. **Area** — which part of the codebase it touches

New contributors can filter for `difficulty:beginner`, `size:s` and `status:ready`. Maintainers can combine `priority:critical` and `status:blocked` to find urgent issues that need attention.

---

## Label Categories

### Priority

How urgent is this issue?

| Label | Meaning | Example |
|:---|:---|:---|
| `priority:critical` | Production-breaking bug, security issue, or release blocker. Drop everything. | A regression that crashes `validate()` on valid input |
| `priority:high` | Important and time-sensitive. Should be picked up this week. | A documented public API returns wrong results for common case |
| `priority:medium` | Solid improvement, not urgent. Pick up this milestone. | Add new pipeline step or improve an existing one |
| `priority:low` | Nice-to-have. May sit in backlog for a while. | Tweak terminology in an internal log message |

---

### Difficulty

How much expertise does this need?

| Label | Meaning | Who should pick it up |
|:---|:---|:---|
| `difficulty:beginner` | A self-contained change with clear instructions | First-time contributors |
| `difficulty:intermediate` | Work across a few modules and their tests | Contributors familiar with the codebase |
| `difficulty:advanced` | Architectural changes or pandas optimization | Contributors familiar with the affected internals |

---

### Size

How much effort will this take?

| Label | Estimate | Typical scope |
|:---|:---|:---|
| `size:xs` | < 30 minutes | Single docstring, tiny fix, comment update |
| `size:s` | < 2 hours | Single function, doc fix, small test addition |
| `size:m` | Half a day | New pipeline step + tests, small refactor |
| `size:l` | 1–2 days | New module, multi-file feature, schema validation |

---

### Type

What kind of change is this?

| Label | Use for |
|:---|:---|
| `type:bug` | Fixing incorrect behavior |
| `type:feature` | Adding new capability |
| `type:docs` | Documentation only |
| `type:testing` | Test suite improvements |
| `type:refactor` | Code restructuring with no behavior change |
| `type:performance` | Speed or memory improvements |
| `type:security` | Security fix or hardening |
| `type:design` | Visual, docs-layout, logo, or product design work |
| `type:accessibility` | Keyboard navigation, screen readers, and other accessibility improvements |
| `type:devops` | GitHub Actions, build pipeline, release tooling |
| `type:discussion` | Needs community input before implementation |

---

### Area

Which part of the codebase does this touch?

| Label | Covers |
|:---|:---|
| `area:python-api` | Python API in `arnio/` — IO, pipeline, conversion |
| `area:pipeline` | Step registry, pipeline executor, custom steps |
| `area:cleaning` | Cleaning primitives — drop_nulls, fill_nulls, dedup, etc. |
| `area:pandas-interop` | pandas adapter, index and dtype handling |
| `area:integrations` | Integrations with external libraries and tools |
| `area:quality` | Data quality engine, profiling, validation, suggestions |
| `area:schema` | Schema definition, type casting, validation |
| `area:docs` | README, architecture docs, guides, examples |
| `area:website` | [Arnio website](https://arniolib.vercel.app/), landing page, tutorials |
| `area:ci-packaging` | GitHub Actions, PyPI wheels, releases |
| `area:benchmarks` | Performance testing, reproduction scripts |
| `area:examples` | Usage examples, notebooks, tutorials |
| `area:developer-experience` | Error messages, CLI tooling, dev setup |
| `area:release` | Version bumping, changelogs, deployment |

---

### Workflow Status

Where is the issue in the lifecycle?

| Label | Meaning |
|:---|:---|
| `status:needs-triage` | New issue, not yet categorized or scoped |
| `status:ready` | Triaged, scoped, ready for a contributor to pick up |
| `status:claimed` | Assigned and being actively worked on |
| `status:blocked` | Cannot proceed — waiting on a decision, dependency, or upstream change |
| `status:needs-maintainer` | Requires maintainer decision or code review |

---

### Other labels

- Use `good-first-issue` for a well-scoped first contribution and `help-wanted` to invite additional help.
- Use `duplicate`, `invalid`, or `wontfix` to explain a closure.
- Dependabot and release tooling use `dependencies`, `autorelease: pending`, and `autorelease: tagged`.

The [label list](labels.yml) includes all repository labels.

### Legacy V1 labels

Keep `area:csv-parser`, `area:cpp-core`, and `memory-safety` on historical issues and pull requests for the [native V1 code](https://github.com/im-anishraj/arnio/tree/legacy/native-v1). For current reports, choose the affected Python area, such as `area:cleaning` or `area:pandas-interop`.

---

## Triage Workflow

When a new issue arrives, work through these steps in order:

### 1. Read and reproduce

- For bugs: try to reproduce locally. If the report lacks information, apply `status:needs-triage` and ask for: OS, Python version, arnio version, minimal reproduction.
- For feature requests: confirm the proposed behavior fits the project scope. If unclear, apply `status:needs-triage` and start a discussion.

### 2. Categorize

Apply labels from each required category:

- ✅ `priority:*` (required)
- ✅ `size:*` (required)
- ✅ `status:*` (required — start with `status:needs-triage`)
- ✅ `type:*` (required)
- ✅ `area:*` (one or more, required)

For contributor tasks, add a `difficulty:*` label based on the expertise needed.

### 3. Scope the issue

A well-triaged issue includes:

- **Context** — why this matters
- **Suggested files** — pointers to where the work lives
- **Scope** — what's in and out of scope
- **Acceptance criteria** — checkboxes the contributor can tick off

If any of these are missing, keep the issue at `status:needs-triage`.

### 4. Set status and assign

- Move to `status:ready` once the issue is fully scoped and ready for pickup
- Move to `status:claimed` when a contributor is assigned
- Move to `status:blocked` if external dependencies appear during work
- Use `status:needs-maintainer` if you need another maintainer's input

---

### 5. Remove status and reassign inactive issues

- Remove `status:claimed` when a contributor does not post a progress update, request a time extension or open a draft/regular PR within 3 days of assignment.
- Unassign or reassign the issue to someone else if the contributor remains inactive after 5 days of no PR, no update or no extension request.

## Worked Example

**Incoming issue title:** "drop_duplicates is slow on large datasets"

**Triage decision:**

| Label | Value | Reasoning |
|:---|:---|:---|
| Priority | `priority:high` | The regression slows a common cleaning step on large inputs |
| Difficulty | `difficulty:advanced` | Requires profiling and optimizing the cleaning engine |
| Size | `size:l` | Hash-based comparison replacement is multi-file |
| Status | `status:ready` | Reproducible, well-scoped, fix path is clear |
| Type | `type:performance` | Performance improvement |
| Area | `area:cleaning` | The step lives in `arnio/clean/_steps.py` |

---

## Quick Reference for Maintainers

When in doubt, default to:

- **Priority** → `priority:medium`
- **Difficulty** → match the complexity of the change
- **Size** → estimate as a maintainer would do it, not as a beginner would
- **Status** → start at `status:needs-triage` if anything is unclear; promote to `status:ready` once scoped
- **Type** → `type:discussion` if direction is unclear

An issue should reach `status:ready` before being advertised as a good first issue.

---

## Questions?

- Open a [Discussion](https://github.com/im-anishraj/arnio/discussions) for triage process questions
- Tag `@im-anishraj` on the issue for category disputes
- See [the contribution guide](../CONTRIBUTING.md) for the contributor-side workflow
