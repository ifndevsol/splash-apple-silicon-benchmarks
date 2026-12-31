# Steering on Metal: two different questions

English · [Русский](STEERING.ru.md) · [简体中文](STEERING.zh-CN.md) · [README](README.md) · [Reproduction](REPRODUCE.md) · [Data](data/) · [Splash Steering](https://github.com/ifndevsol/splash-steering)

**A faster steering kernel is not a faster model by the same percentage.** On this M5 Pro, private per-thread storage fixed the median GPU regressions of the original fused path. On the full model the paired change in decode throughput with two additive directions was below 0.3% on both workloads, with some slower pairs. These are local results, not a throughput guarantee.

## Recompute offline

```sh
python3 -B -m unittest discover
python3 -B native_stats.py
for version in original private; do
  python3 -B steering_stats.py "data/$version.csv.gz" | cmp - "data/$version-summary.csv" || exit 1
done
python3 -B tail_stats.py data/tails.csv.gz | cmp - data/tails-summary.csv || exit 1
python3 -B tail_stats.py --full data/long.csv.gz | cmp - data/long-summary.csv || exit 1
shasum -a 256 -c SHA256SUMS
```

## 1. Isolating the GPU operation

Apple M5 Pro, 16 GPU cores, 24 GiB, macOS 27.3.1, Xcode 27.3, AC power. No model in the timed loop; managed server weights released, no competing requests recorded. No shader validation during timing. Thermal state nominal at the sampled boundaries; clocks were not locked.

`seq` calls Splash's production single-direction operator N times; `batch` calls `addSequence` once, with the same directions in the same order. For `n=1` these are two API paths into the same kernel (A/A), not two implementations. The disabled control must record no dispatches. BF16 and FP32 activations, 2,048 columns, 1/16/64/65/512 physical rows; 512 threads up to 64 rows, 128 thereafter. Contiguous rows, not mixed-lane performance. Deterministic synthetic BF16 directions. `add` uses 0.125, `project` uses 0.25, `mixed` alternates projection then addition. This tests instruction paths, not linguistic quality.

Every case starts with four warm-up pairs (one single-stack and three repeated). Each timed command repeats 36 stacks in place with full mask overlap on the same buffers; input is reset before each arm. There is one submission per arm, not a CPU round trip per direction. The final bytes must match for each pair. The repetition amortizes command overhead and reuses hot data. It does **not** simulate model layers, weight traffic or independent token samples.

`fusion.csv.gz` is the discovery run; do not pool it with confirmation. The confirmation alternated original/private process order across six blocks. Cases shuffled per block, 20 pairs per case per block, alternating AB/BA. 120 pairs per case, 120 multi-direction cases plus 10 A/A controls **per implementation**. GPU time comes from Metal command-buffer timestamps. Host is elapsed construction + submit (including validation, encoding and commit), not CPU utilization. Wall spans construction through wait, excluding reset, destruction and comparison. Host and GPU can overlap. Raw times describe a command; summaries divide by 36, not by N. Changes are medians of paired `(batch/seq − 1) × 100`, not ratios of medians. Negative is faster. Median and nearest-rank p95/p99 below describe amortized GPU time per stack; tail columns are for the new path.

| dtype | rows | mix | N | seq µs | new µs | Δ GPU | Δ host | Δ wall | p95 µs | p99 µs |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bf16 | 16 | add | 2 | 2.844 | 2.073 | -27.446% | -10.788% | -11.582% | 2.111 | 2.125 |
| bf16 | 16 | mixed | 2 | 3.143 | 2.303 | -27.152% | -10.868% | -12.437% | 2.333 | 13.278 |
| bf16 | 16 | mixed | 3 | 4.822 | 2.688 | -44.497% | -32.851% | -25.820% | 2.721 | 10.774 |
| bf16 | 16 | mixed | 8 | 12.454 | 4.052 | -67.498% | -69.011% | -56.891% | 4.090 | 15.772 |
| bf16 | 16 | project | 2 | 3.427 | 2.525 | -26.543% | -11.396% | -12.871% | 2.554 | 3.025 |
| fp32 | 512 | project | 2 | 28.427 | 14.010 | -50.483% | -11.458% | -40.300% | 15.118 | 26.392 |

The original fused version won 91/120 multi-direction cases by paired median GPU time. Two projections cost **10.4% more** at BF16/16 and **52.9% more** at FP32/512. For 2,048 columns, the new kernel keeps intermediate values private to each thread and shares only the projection reduction. No claim is made about register allocation by the compiler. Other widths retain the previous implementation. New GPU medians improved by 25.788–82.057% across the tested multi-direction cases; every block median had the same sign. The largest absolute GPU A/A median was 1.958%. GPU p95 improved in all 120, but p99 was worse in **15/120** (wall p99: 13/120). A p99 based on 120 observations is sensitive to individual outliers. See the [original](data/original-summary.csv) and [new](data/private-summary.csv) tables for every case, including block extrema, buffer sizes and host substeps. No direct DRAM traffic, occupancy, power or energy measurements.

### Does the largest p99 regression repeat?

**Not in a longer, separate run.** The largest relative GPU p99 increase in the confirmation matrix was BF16, 16 rows, two directions, `mixed`: 3.1863 → 13.2778 µs. That estimate used the second-slowest command of 120 per arm. We selected this case after seeing that result and repeated it alongside three controls, not as a new random sample of all shapes.

Six blocks of 500 pairs per case, same M5 Pro, 2,048 columns. Each entry is **sequential → sequence API**, µs per stack (command duration divided by 36), not per token. Last columns count blocks in which the sequence API had a strictly lower p99. All sampled thermal states were nominal. The shader was unchanged. This run used the additional host and output checks in the [reproduction notes](REPRODUCE.md).

| Case | GPU median | GPU p95 | GPU p99 | Wall p99 | GPU wins | Wall wins |
|---|---:|---:|---:|---:|---:|---:|
| A/A | 1.4387 → 1.4387 | 1.4514 → 1.4525 | 1.4549 → 1.4583 | 6.5474 → 6.4815 | 3/6 | 3/6 |
| add | 2.8507 → 2.0845 | 4.9931 → 3.7153 | 13.5556 → 9.6111 | 20.8102 → 15.6713 | 6/6 | 6/6 |
| mixed | 3.1400 → 2.3137 | 3.1678 → 2.3368 | 3.3125 → 2.4363 | 8.9965 → 8.4907 | 6/6 | 6/6 |
| project | 3.4201 → 2.5347 | 3.4549 → 2.5590 | 3.6944 → 2.9653 | 10.0081 → 8.7118 | 6/6 | 6/6 |

At 3,000 observations per arm, nearest-rank p99 leaves 30 slow observations above the selected rank. The `add` case still shows noticeable variability on both paths. This targeted retest cannot establish the cause of the earlier spike or rule out regressions for other shapes. Do not pool it with the original experiment. [Raw records](data/tails.csv.gz) · [Summary](data/tails-summary.csv)

### Full matrix: 3,000 pairs per case

We repeated the **entire** matrix with the same checks as the focused retest, without its case filter. This is a separate run of the private-storage shader against sequential dispatches, not a second test of the old shader. Six blocks × 500 pairs × 130 cases × two arms gave **780,000 commands**, including ten single-direction A/A cases. All recorded thermal samples were nominal. Both outputs matched the saved 36-stack reference in every timed pair.

Each cell summarizes the **per-case paired median changes**. Each configuration has equal weight; ranges are minima and maxima, not confidence intervals. Wall spans graph construction through completion of the command, not the model response. Negative means less time.

| Directions | Cases | GPU median | GPU range | Wall median | Wall range |
|---:|---:|---:|---:|---:|---:|
| 2 | 30 | -33.1% | -57.2% … -25.2% | -18.0% | -47.7% … -11.2% |
| 3 | 30 | -48.7% | -67.9% … -41.9% | -32.4% | -56.8% … -26.4% |
| 4 | 30 | -58.0% | -73.5% … -50.3% | -41.6% | -65.2% … -36.0% |
| 8 | 30 | -70.3% | -82.0% … -61.3% | -59.3% | -77.4% … -53.9% |

For example, BF16, 16 rows and two additions took **2.8623 → 2.0868 µs** on the GPU and **6.9381 → 6.1042 µs** wall time per stack (arm medians). The single-direction controls ranged from −0.269% to +0.171% for GPU and −0.260% to +0.241% for wall time.

**Rare delays:** using all 3,000 observations per arm within each case, the median, p95 and p99 were lower for both GPU and wall in all 120 multi-direction cases. None of the 15 GPU or 13 wall p99 regressions from the shorter experiment repeated at this sample size. Looking at individual blocks instead, p99 improved in **720/720** GPU and **713/720** wall comparisons. With BF16, one row and two additions, wall p99 fell from 7.8426 to 7.6887 µs overall but was lower in only two of six blocks. This is not a bound on individual delays or an explanation of the earlier spikes.

[Raw commands](data/long.csv.gz) · [Per-case table](data/long-summary.csv) · [Reproduction](REPRODUCE.md)

## 2. What reached Qwen4?

Offline native decode-profile harness, not HTTP. Qwen4-35B-A3B UD-IQ4_XS, NVFP4 KV, FP32 state, fixed step ceiling 8, batch 1, context 4096, configured memory limit 18,038,862,643 bytes. DFlash2 unmodified. Z: no steering; A: `ru`; S/F: `ru` then `verbosity` with identical additive 0.01 scales, sequential/fused. No claim about useful coefficients. The vectors remain loaded in all arms. The reported peak (17,173,406,992 bytes) is the high-water mark of live backend buffers, not per-request RSS or a measured memory saving.

One warm-up block (−1) then 12 four-arm blocks per built-in fixture (39 and 512 prompt tokens), order ZAFS / ASZF / SFAZ / FZSA. Exactly 128 retained tokens per run. `first` is native time to the first returned **group**, not client TTFT. `tps` is tokens divided by summed wall time of decode cycles. Times are ms. `total` includes prefill. The paired comparison below is exclusively F versus S. All their output digests and per-cycle row/token counts matched. Expert read-byte counters (including read-ahead) differed in some pairs. Z and A can change token paths and speculative acceptance, so their rates are not a kernel cost estimate. After counting, memory pressure was briefly reported as warning; chat started only after normal pressure returned. Separate processes per workload, not independent machine replications.

**Why this is not evidence of faster generation.** The orders balance consecutive arms within each block, not across blocks. Including boundaries gives six F→S vs three S→F transitions per workload, excluding warm-up. Among pairs with identical expert read-byte counts at every cycle, the median throughput changes are +0.090% (counting, five pairs) and −0.038% (chat, four pairs). These small post-hoc subsets do not control for cache state or prove causality. We can claim a reduction in median kernel time on this Mac, not an end-to-end speedup.

```text
counting 12 warm runs per arm; medians
arm tps pp_tps prefill first total tokens_cycle cycle_ms
Z 245.798 855.365 45.595 67.588 566.423 5.333 21.698
A 313.196 850.562 45.852 67.409 454.489 6.737 21.510
S 312.690 848.149 45.982 67.453 455.427 6.737 21.545
F 312.988 854.689 45.631 67.062 454.596 6.737 21.524
same expert read-byte counts at every cycle: 5
matched subset only: median tps change +0.090%
tps: median change +0.182% [-1.676, +1.370], positive 9/12
total: median change -0.250% [-0.929, +1.415], positive 3/12
prefill: median change -0.799% [-1.186, +2.870], positive 3/12
first: median change -0.561% [-0.999, +1.360], positive 1/12
chat 12 warm runs per arm; medians
arm tps pp_tps prefill first total tokens_cycle cycle_ms
Z 140.211 3054.384 167.696 189.898 1082.551 2.909 20.748
A 131.851 3044.675 168.219 189.433 1140.546 2.783 21.104
S 124.050 3045.056 168.143 190.177 1204.782 2.612 21.058
F 124.561 3022.774 169.381 191.621 1195.181 2.612 20.972
same expert read-byte counts at every cycle: 4
matched subset only: median tps change -0.038%
tps: median change +0.248% [-0.163, +1.792], positive 9/12
total: median change -0.237% [-1.358, -0.045], positive 0/12
prefill: median change -0.766% [-2.359, +1.383], positive 3/12
first: median change -0.659% [-2.189, +1.388], positive 3/12
```

## Rerunning on a Mac

See [reproduction notes](REPRODUCE.md). Data and reports: [CC BY 4.0](LICENSE-CC-BY-4.0); code and experimental patches: [Apache 2.0](LICENSE), [NOTICE](NOTICE).
