# Phase 2 performance measurements

On this machine the updated Arnio build had a lower pooled median than the fastest pandas implementation tested for **all 12 synthetic workloads** at both 100,000 and one million rows. The first Phase 2 build led in 7 of 12 at each size. The largest improvement among the five newly optimized workloads was cleaning one million unique Arrow strings, down from 72.58 ms to 23.10 ms.

Two comparisons were close enough to change winners between rounds. At one million rows, numeric validation took 1.986 ms for Arnio and 2.057 ms for pandas. At 100,000 rows, the protected join took 2.799 ms for Arnio and 2.846 ms for pandas. Treat those two results as near ties. Across the 24 workload and size combinations, Arnio led in both rounds in 22.

Some workloads outside the five targets took longer than in the first Phase 2 measurements. For example, integer deduplication went from 40.22 ms to 45.18 ms at one million rows. The previous measurements were collected separately, so they cannot establish whether that difference came from the code or run-to-run variation.

These Windows measurements cover the Python code shipped in Arnio 2.4.0. The benchmarks ran before the version bump, so the development builds and the published 2.3.0 baseline all show 2.3.0 in their metadata. The [current samples](performance-rerun.json) and [first Phase 2 samples](performance-results.json) distinguish the builds by the SHA-256 digest of their Python sources.

## What changed in the second pass

- **Repeated object strings.** A bounded dictionary stores edited strings and writes their references directly into the result. It holds up to 8,192 different labels at a time. Mixed objects and missing sentinels keep their original representation.
- **Repeated and unique Arrow strings.** For large columns, a full ASCII check lets Arnio use single-byte trim and case kernels. The trim set includes the four ASCII separators that Arrow’s default ASCII trim leaves behind. Any non-ASCII string keeps the column on the Unicode path. The benchmark uses the original thread limits.
- **Numeric validation.** The fast path verifies the field type, null policy and bounds together. One unsigned maximum can prove a signed integer lies in a range starting at zero when the upper bound fits in its signed type. Failed checks still produce issues in source order. Allowed values, uniqueness, custom fields and unsupported dtypes use the normal validation rules.
- **Protected left joins.** The counter reads the underlying native integer array without asking NumPy to copy a read-only Series view. Once coverage and multiplicity are known, a compact key domain can index the right payload directly. Both input snapshots, stale-input detection, exact protected totals and row-count checks remain in force.

Earlier changes also combined compatible consecutive text operations, packed eligible row tuples for duplicate detection, and added dense and sparse join forecasts. The public calling conventions and runtime dependencies are unchanged.

## Synthetic results

The [runner](../tools/benchmark_phase2.py) uses the same workloads and pandas implementations as the first pass. **Current** and **pandas** times are medians in milliseconds over 14 measurements per implementation, seven in each of two fresh processes. **Previous** gives the first Phase 2 build’s five-sample median for context. Those earlier samples are excluded from the current comparisons.

**Speedup** divides the faster tested pandas median by the current Arnio median. Above 1× favors Arnio. **Runs A / B** shows the individual rounds, so small or inconsistent margins are visible. The last column reports the highest peak working set in MiB across the two runs for Arnio and the fastest tested pandas method. A dash indicates that only one pandas implementation was measured.

### One million rows

| Workload | Previous | Current | pandas | Other pandas | Speedup | Runs A / B | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Repeated Python strings | 55.112 | 56.492 | 233.250 | 82.713 | 1.46× | 1.52× / 1.37× | 142.5 / 127.1 |
| Unique Python strings | 184.288 | 182.462 | 242.974 | 322.873 | 1.33× | 1.33× / 1.35× | 270.3 / 305.6 |
| Repeated object strings | 59.421 | 41.874 | 236.983 | 46.582 | 1.11× | 1.08× / 1.07× | 126.9 / 127.0 |
| Repeated Arrow strings | 50.586 | 23.769 | 68.629 | 52.833 | 2.22× | 2.17× / 2.33× | 173.3 / 161.5 |
| Unique Arrow strings | 72.577 | 23.096 | 69.085 | 269.789 | 2.99× | 3.06× / 3.15× | 212.6 / 213.4 |
| Clean and deduplicate | 121.110 | 124.464 | 365.296 | 187.707 | 1.51× | 1.51× / 1.51× | 142.8 / 158.2 |
| Numeric validation | 2.998 | 1.986 | 5.544 | 2.057 | 1.04× | 0.97× / 1.27× | 117.8 / 117.5 |
| Dense join forecast | 10.046 | 7.922 | 11.666 | — | 1.47× | 1.42× / 1.51× | 119.2 / 117.6 |
| Sparse join forecast | 43.151 | 44.292 | 118.267 | — | 2.67× | 2.63× / 2.65× | 133.0 / 130.9 |
| 4× expansion forecast | 15.780 | 13.477 | 24.051 | — | 1.78× | 1.84× / 1.79× | 126.8 / 120.3 |
| Protected left join | 23.621 | 16.443 | 41.438 | 21.341 | 1.30× | 1.32× / 1.27× | 142.2 / 129.7 |
| Integer deduplication | 40.220 | 45.183 | 78.757 | — | 1.74× | 1.72× / 1.73× | 151.5 / 144.1 |

### 100,000 rows

| Workload | Previous | Current | pandas | Other pandas | Speedup | Runs A / B | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Repeated Python strings | 7.319 | 7.680 | 23.837 | 9.583 | 1.25× | 1.49× / 1.12× | 94.0 / 92.4 |
| Unique Python strings | 15.617 | 16.730 | 22.901 | 33.143 | 1.37× | 1.24× / 1.64× | 108.3 / 110.3 |
| Repeated object strings | 7.747 | 4.631 | 24.177 | 5.243 | 1.13× | 1.10× / 1.16× | 92.5 / 93.8 |
| Repeated Arrow strings | 6.956 | 2.869 | 7.273 | 5.828 | 2.03× | 1.96× / 2.09× | 99.3 / 100.8 |
| Unique Arrow strings | 7.869 | 3.036 | 7.173 | 27.044 | 2.36× | 2.52× / 2.22× | 101.9 / 102.6 |
| Clean and deduplicate | 15.132 | 15.095 | 39.967 | 20.585 | 1.36× | 1.51× / 1.24× | 94.5 / 97.1 |
| Numeric validation | 0.704 | 0.437 | 0.787 | 0.649 | 1.49× | 1.45× / 1.48× | 90.1 / 90.2 |
| Dense join forecast | 1.710 | 1.370 | 2.425 | — | 1.77× | 1.73× / 1.78× | 91.5 / 90.8 |
| Sparse join forecast | 2.842 | 2.945 | 6.072 | — | 2.06× | 1.93× / 1.95× | 92.9 / 93.1 |
| 4× expansion forecast | 1.955 | 1.795 | 4.228 | — | 2.36× | 2.33× / 2.49× | 92.2 / 91.7 |
| Protected left join | 4.064 | 2.799 | 6.392 | 2.846 | 1.02× | 1.02× / 0.95× | 93.9 / 93.0 |
| Integer deduplication | 4.384 | 4.996 | 7.566 | — | 1.51× | 1.48× / 1.38× | 94.1 / 94.4 |

## NYC taxi trips

The independent real-data check uses 2,964,624 [NYC Taxi and Limousine Commission](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) yellow taxi trips from January 2024 and a 265-row taxi zone lookup. The join adds the borough for each pickup location. Total amounts were checked for rounding error before conversion to integer cents. Each method ran seven times after one warm-up.

| Workload | Previous | Current | pandas | Other pandas | Speedup | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense join forecast | 32.875 | 21.708 | 27.148 | — | 1.25× | 288.3 / 288.2 |
| Protected left join | 94.148 | 82.191 | 147.117 | 90.932 | 1.11× | 354.0 / 309.0 |

The protected join took 82.19 ms. The pandas lookup took 90.93 ms and the validated merge took 147.12 ms. Arnio used about 45 MiB more peak process memory than the fastest tested pandas method.

The full result matched pandas. Every trip matched a zone, five zones were unused, and the sum remained 7,945,638,428 cents. Duplicating the busiest pickup zone caused Arnio to block a join that would have added 145,240 rows.

## How the comparisons work

- **Text** trims and lowercases padded store names. Repeated inputs use 128 possible labels. Unique inputs use a different label for each non-null row. Python and Arrow string arrays have every 31st entry missing. The object case uses only strings. The usual pandas expression applies `.str.strip().str.lower()` and assigns the result to a new frame. The other version cleans distinct values and gathers by code, or uses a single `map` with a dtype conversion for unique inputs.
- **Clean and deduplicate** keeps the first occurrence of each cleaned Python string and quantity pair. **Integer deduplication** uses two integer columns. Both reset the index.
- **Numeric validation** checks two valid, non-null columns against inclusive ranges. It compares the pass flag of `ar.validate(..., max_errors=0)` with `between().all()` and a second implementation using minima and maxima with `skipna=False`. It measures the cost of accepting valid data. Producing many individual errors is a different workload.
- **Forecast** computes a left join's row count, extra matches, many-to-many key count, unmatched positions on both sides, protected totals and blocking decision. The pandas comparison uses counts, membership checks and weighted sums. Neither side constructs a joined table. The dense case has 256 possible integer keys. The sparse case uses one quarter as many possible IDs as input rows, starting at 2⁵⁴. The expansion case repeats each right key four times and must block.
- **Protected left join** includes `preview_merge` and confirmed application with an m:1 relationship, row limit and protected total. The pandas comparison uses `merge(validate="m:1")` with row and sum checks. The alternative maps one column through a unique index and checks rows and totals. These pandas implementations handle the fixture's non-null integers and bounded sums. Arnio also captures snapshots and evaluates its broader guard rules.

## Correctness checks

The test suite ran against a wheel built from the source distribution. [The regression tests](../tests/test_fast_paths.py) exercise nulls, integer overflow, Unicode, order, stale inputs, unchanged source frames and fallback behavior. An additional 39 audit cases and five README examples passed on each installation. Each installation matched detailed validation on 500 randomized numeric inputs. It also passed the same 500 seeded join forecasts against independently calculated counts and totals, including 29 confirmed left joins compared with pandas.

| Python | pandas | Passed | Skipped | Missing optional dependencies |
| --- | --- | ---: | ---: | --- |
| 3.10 | 1.5.0 | 600 | 12 | PyArrow |
| 3.11 | 2.3.3 | 612 | 0 | — |
| 3.12 | 3.1.2 | 595 | 17 | PyArrow, PyYAML |
| 3.13 | 3.1.2 | 612 | 0 | — |

## Reproduce the measurements

Run these commands from the checkout in a fresh Python 3.13 virtual environment. The benchmark uses isolated workers, so install the build being measured. Reinstall after changing the source.

```sh
python -m pip install . "pandas==3.1.2" "numpy==2.5.5" "pyarrow==26.0.0" psutil
python -I tools/benchmark_phase2.py --rows 1000000 100000 --repeat 7 --output round-a.json
python -I tools/benchmark_phase2.py --rows 100000 1000000 --repeat 7 --output round-b.json
```

Pool the two lists of `samples_ms` for each row count, case and method before taking their median. Select the lower of the pandas medians. The individual rounds use the same calculation with seven samples each. The runner supports `--cases` to limit the workloads and `--reference` to compare a separate trusted installation of Arnio.

For the taxi run, put the [January 2024 yellow trip file](https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-01.parquet) and [zone lookup](https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv) in `../tlc`. The current samples include both input hashes.

```sh
python -I tools/benchmark_phase2.py --taxi-dir ../tlc --cases forecast join --rows 2964624 --repeat 7 --output taxi.json
```

### Measurement limits

Measured on 14 December 2026 on Windows 11 with an Intel Core i5-12450H, 16 GB RAM, Python 3.13.15, pandas 3.1.2, NumPy 2.5.5 and PyArrow 26.0.0. Synthetic inputs use seed 20261214. OpenBLAS, MKL and OpenMP thread limits were set to one.

Each workload, size and method runs in a fresh process per round. The runner rotates method order, warms up once and collects garbage before each timed call. Elapsed time excludes imports, input construction, file reads and verification. Peak working set includes setup, warm-up and timed calls. It is measured before correctness checks.

Each worker compares its result with pandas on a fresh fixture and checks the primary input for changes. Table comparisons include values, row order, index and dtypes. The trials in each process share warmed caches. These results describe one machine and the implementations tested here. Small differences may reverse across runs.

---

[Arnio — Trust every DataFrame.](https://arniolib.vercel.app/) · [Documentation](https://arniolib.vercel.app/docs.html)
