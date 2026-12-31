# Splash on Apple Silicon · M5 Pro

English · [Русский](README.ru.md) · [简体中文](README.zh-CN.md)

**Separate study:** [Metal steering: old vs new, including full-model results](STEERING.md).

**What ran just before the request mattered.** The first counting completion after a UART/DMA question decoded 18.03% more slowly than after a pause (median of four paired changes). Expert misses rose sharply. An immediate repeat largely closed the gap. This is a synthetic contrast, not an estimate of chat performance or a promised speedup.

## Reproduce the tables

Python 3.9+ standard library, from the project root. No network, server, weights, GPU or Apple tools needed. The test checks the evidence against [SHA256SUMS](SHA256SUMS) and compares the output with both READMEs.

```sh
python3 -B analyze.py
python3 -B test_analysis.py
```

This reproduces the **analysis**, not a fresh inference run. The server was a **modified fork of Splash 1.9.2**, not stock. The exact build, model files and machine-specific collectors are not distributed. One Apple M5 Pro, 16 GPU cores, 24 GB, AC power; Qwen4-35B-A3B UD-IQ4_XS, 6,676 slots for 10,240 experts, DFlash2 unchanged, `verify_rows=auto`. Do not extrapolate to other memory budgets, builds or workloads.

## Protocol

- **Inputs.** [Original fixtures](data/fixtures.json): `count` via `/v1/completions`, Russian `text` via `/v1/chat/completions`. Merge each with `common`, the served model ID and a fresh `cache_salt`. Seed 11, temperature 0, explicit `steering: {}`, 384 output tokens, EOS ignored. A single server instance, no competing requests or cached prompt tokens according to collection checks. A salt isolates prefix reuse, not expert residency. After requests the server reported nominal thermal state and memory pressure warning, not clock speeds.
- **Render control.** Warm `text:A`, `count:A` (weights restored on the first request). A runs a timer; B adds offscreen 1920×1080 rendering in the same helper. Blocks: `text:ABBA count:BAAB text:BAAB count:ABBA count:ABBA text:BAAB count:BAAB text:ABBA`. Pair adjacent samples within each block. `repeat` keeps pairs where both requests followed counting. All counting outputs shared a SHA-256 digest; the 16 measured render-study text outputs were distinct. Adaptive verification can change the work per response. Overlapping ranges do not establish a rendering penalty or rule out heavier contention.
- **Switch control.** After the separate read test, prime with counting. Execute `TP PT PT TP` without rendering. T: text trigger → count T1 → count T2. P: sleep for the most recent trigger’s full collection duration → count P1 → count P2. Actual wake times were not measured. One T1 took 49 cycles; the 48-cycle comparison excludes it. No new PLE table rows in these 16 counting decodes. Expert turnover is plausible, but scheduler history also changed. No eviction policy was tested.

## Results

Medians [min, max] except trace ratios [p10, p90]. Each switch row summarizes four observations. Δ is `100 × (numerator / denominator − 1)` per pair, then the median, not a ratio of medians. `tok/s` is server decode throughput, not client throughput. `minus-host` is hypothetical tok/s.

N = 55 · Σ tokens = 21120

| Task | Arm | n | tok/s | ms/cycle |
|---|---|---|---|---|
| count | A | 8 | 310.30 [258.20, 316.90] | 25.47 |
| count | B | 8 | 305.80 [244.60, 314.60] | 25.69 |
| text | A | 8 | 96.05 [84.00, 119.60] | 26.65 |
| text | B | 8 | 94.40 [88.80, 106.50] | 27.19 |

B: FPS 37.20 [33.33, 41.91] · GPU interval % 1.99 [1.67, 2.54]

| Count | pairs | Δ(B/A)% |
|---|---|---|
| all | 8 | -1.38 [-20.04, 17.43] |
| repeat | 5 | -0.95 [-2.87, -0.57] |

| ID | tok/s | ms/cycle | misses | MiB/cycle | host-ms/cycle | prefill-ms | client-s |
|---|---|---|---|---|---|---|---|
| T1 | 259.35 | 30.55 | 933.50 | 74.13 | 5.43 | 305.27 | 1.795 |
| T2 | 309.70 | 25.56 | 42.50 | 37.03 | 0.35 | 57.28 | 1.307 |
| P1 | 312.35 | 25.34 | 37.50 | 34.66 | 0.33 | 70.43 | 1.313 |
| P2 | 313.40 | 25.26 | 11.50 | 33.29 | 0.14 | 56.34 | 1.294 |

Δ(T1/P1)%: -19.17, -17.93, -18.13, -14.87 · median -18.03

T1: misses 870–1040 · 48 cycles (n=3): 261.80 [256.90, 263.40] tok/s

P1: misses 11–48 · 48 cycles (n=4): 312.35 [309.40, 319.00] tok/s

| Run | tok/s | minus-host | >1× | ratio | >1×(257–384) | ratio(257–384) |
|---|---|---|---|---|---|---|
| 0 | 96.95 | 101.94 | 0/81 | 1.000 [1.000, 1.000] | 0/81 | 1.000 [1.000, 1.000] |
| 1 | 69.65 | 71.78 | 81/81 | 1.399 [1.372, 1.425] | 81/81 | 1.757 [1.697, 1.844] |
| 2 | 76.42 | 79.11 | 81/81 | 1.260 [1.231, 1.318] | 81/81 | 1.043 [1.034, 1.059] |
| 3 | 85.12 | 88.99 | 81/81 | 1.110 [1.103, 1.121] | 81/81 | 1.141 [1.127, 1.157] |

Read GB/s (n=20): 260.66 [246.76, 272.54]

## Reading the evidence

- [requests.csv](data/requests.csv) preserves collection order, including warm-up, prime and triggers. `prompt`/`output` are token counts; `hash` covers the UTF-8 output, not included. `rate` and `tpc` are logged tok/s and tok/cycle. `ms` and `gpu_ms` are decode wall and GPU counter deltas. `ms_cycle` divides wall ms by scheduler decode batches; client `wall` is seconds including prefill. `frame_pct` divides summed render GPU intervals by helper elapsed time × 100, not GPU utilization.
- Switch-only `prefill_*` and `decode_*` are counter differences. `read` counts nonresident expert lookups including repeats; `read_bytes` includes read-ahead, not physical SSD traffic. Divide bytes by 2²⁰ and cycles for MiB/cycle. `work` is host work in ms and may overlap GPU execution; `table` counts rows read; stage `wall` is ms. Missing fields are unmeasured, not zero.
- [cycles.csv.gz](data/cycles.csv.gz) is an independent earlier profile: four aligned runs × 1,024 cycles. From cycle records we retain rows, tokens, wall/GPU/host-only ms and expert bytes. From 41 host steps per cycle we retain 83 buffer durations (`before` and `beside` per step, final `after`), end minus start rounded to ns. No absolute clocks or process identifiers. Positions are not individual kernels. For each window select run-0 medians above 50 µs, divide each run’s position median by its reference, then take sorted indices `floor((n−1)p)`. `>1×` counts increases. Broad slowing does not identify a shader or prove throttling. Throughput divides total tokens by summed wall seconds; subtracting `host_only` assumes everything else stays fixed.
- [read.csv](data/read.csv): four negative-index warm-ups, then 20 trials. Each buffer reads 128 MiB × 32 with a CPU XOR check. Decimal GB/s measures logical sequential reads, not model DRAM traffic or a throughput ceiling.

## Optional macOS examples

Build only (Xcode SDK). [render.mm](examples/render.mm) accepts A/B on stdin, S to stop a measurement, Q between measurements to quit. [read.mm](examples/read.mm) is a standalone microbenchmark. Running either uses Metal; shaders compile at runtime. Neither is called by the analysis.

```sh
out=$(mktemp -d) || exit 1
for name in read render; do
  xcrun -sdk macosx clang++ -std=c++20 -O2 -Wall -Werror -fobjc-arc \
    -framework Foundation -framework Metal "examples/$name.mm" -o "$out/$name" || exit 1
done
```

License: see [LICENSE](LICENSE).

## Engine and test inputs

The [steering study](STEERING.md) compares two ways to apply vectors in [Splash Steering](https://github.com/ifndevsol/splash-steering). Neither model weights nor vectors are distributed.

[Splash 1.9.2 — Inco AI and contributors](https://github.com/incoai/splash/tree/1.9.2) · [SVEC0001 / liuzl](https://github.com/liuzl/splash/commit/e4ee1998d049b170d5251182aa1b7a92605cee31) · [Test vectors by Cudecnik](https://huggingface.co/Cudecnik/Qwen4-35B-A3B-steering-matrix/tree/671ab98d43978f1dc621cb91310d75de6c75a3d2) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/))

## License and attribution

Code: [Apache 2.0](LICENSE). Retain applicable [notices](NOTICE) when redistributing.
Reports (README*, STEERING*, REPRODUCE.md) and `data/`: [CC BY 4.0](LICENSE-CC-BY-4.0). When sharing, credit the author, link the source and license, and indicate changes.

[ifndevsol — Splash on Apple Silicon: M5 Pro benchmarks](https://github.com/ifndevsol/splash-apple-silicon-benchmarks) · [CITATION.cff](CITATION.cff)