# Cleaning previews under load

## What was measured

A preview traces changes and retains snapshots. A plain cleaning operation returns a transformed table. Compare cleaning with cleaning, and one preview implementation with the other.

In [run A](https://github.com/im-anishraj/arnio/actions/runs/49098000897/job/151029358657), the updated preview used 65.6% less elapsed time and 14.4% less peak process memory than [the first draft](https://github.com/im-anishraj/arnio/commit/1d922cee36a35141a09dba0c3df5c4a9f1f221ed) at one million rows. In [run B](https://github.com/im-anishraj/arnio/actions/runs/49098238473/job/151030119306), the corresponding reductions were 62.3% and 14.4%. Both runs used the same preview code. The second runner took longer across all five methods.

| One million rows | Run A time | Run B time | Run A peak RSS | Run B peak RSS |
| --- | ---: | ---: | ---: | ---: |
| pandas | 309.5 ms | 503.3 ms | 325.0 MiB | 325.0 MiB |
| Polars | 217.2 ms | 321.5 ms | 263.5 MiB | 263.7 MiB |
| Arnio clean | 311.5 ms | 490.7 ms | 319.4 MiB | 319.6 MiB |
| Updated preview | 1445.6 ms | 2548.6 ms | 395.1 MiB | 395.3 MiB |
| Original preview | 4198.5 ms | 6763.7 ms | 461.8 MiB | 461.7 MiB |

| Preview scale, run A | Original time | Updated time | Original peak RSS | Updated peak RSS |
| --- | ---: | ---: | ---: | ---: |
| 1,000 rows | 6.14 ms | 5.38 ms | 76.61 MiB | 77.27 MiB |
| 100,000 rows | 389.77 ms | 131.86 ms | 113.04 MiB | 106.30 MiB |
| 1,000,000 rows | 4198.51 ms | 1445.64 ms | 461.79 MiB | 395.10 MiB |

The 1,000-row case used slightly more memory in the updated preview. Setup dominates small workloads. The [raw samples](preview-results.json) include every measured trial.

## Method

- The [benchmark](../tools/benchmark_preview.py) creates two columns, an ASCII customer identifier and an integer amount. Per hundred input rows it inserts one pre-existing duplicate and one pair that collides after trimming and lowercasing. Twenty IDs change in each of the two text operations.
- The three cleaning implementations keep the first matching row and preserve input order. Each result is checked row by row against a generated reference. Both preview implementations must identify the exact collision groups, changed-cell counts and proposed removals. On one million rows, that is 10,000 collision groups and 20,000 proposed removals. The protected key blocks application.
- Each trial starts in a new process. Elapsed time excludes setup and validation. Linux peak resident set size includes interpreter, imports and input construction. Take the median of three trials for each metric separately. Order rotates by trial. Polars and OpenBLAS each use one thread.
- Inputs start in the native table type of each library. pandas uses Python-backed strings. There is no I/O, conversion benchmark, warm service, arbitrary Unicode workload or inference about production capacity. The updated preview reuses duplicate masks, tracks original positions with an index and limits Python key grouping to repeated identifiers.
- A run with wider frames, null-heavy data, mixed object columns or many overlapping collisions may behave differently. Avoid universal speed claims. The preview retains the input and output and may require substantial memory. Measure representative data on the target machine.

## Reproduce on Linux

Use a fresh Python 3.13 environment from the root of this checkout. For matching dependency versions use Python 3.13.18.

```bash
python -m pip install . pandas==3.1.2 polars==1.35.2
git worktree add --detach ../arnio-preview-base 1d922cee36a35141a09dba0c3df5c4a9f1f221ed
POLARS_MAX_THREADS=1 OPENBLAS_NUM_THREADS=1 python -I tools/benchmark_preview.py \
  --sizes 1000 100000 1000000 --reference ../arnio-preview-base --output results.json
```

Omit `--reference` to measure only the current checkout and cleaning alternatives. The reference directory must be a trusted checkout since the benchmark imports Python code from it.

## When to use each tool

| Task | Starting point |
| --- | --- |
| Clean a table with known rules | Use [pandas duplicate masks](https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.duplicated.html) for a pandas workflow or [Polars unique](https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.unique.html) when already using Polars. |
| Validate a contract | [Pandera schemas](https://pandera.readthedocs.io/en/stable/dataframe_schemas.html) cover column and multi-column uniqueness. [Lazy validation](https://pandera.readthedocs.io/en/stable/lazy_validation.html) collects failure cases. We did not time schema validation. |
| Inspect one identifier before editing | Use `ar.preview_keys` in Arnio 2.1.0 to identify the first operation that combines previously distinct text IDs. |
| Review multiple cleaning steps and locate affected original rows | Try the development [cleaning preview](cleaning-preview.md) when tracking transformations is worth the extra time and memory. |

The comparison covers these specific operations. It establishes no claim of feature exclusivity.
