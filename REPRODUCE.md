# Reproduce the steering measurements

English · [Русский](REPRODUCE.ru.md) · [简体中文](REPRODUCE.zh-CN.md) · [Overview](README.md)

Run the [offline checks](STEERING.md) first. Live commands below require an idle compatible Apple Silicon Mac, Xcode and Metal 4. **Never patch a serving checkout.** Use disposable, separate copies of the [Splash Steering](https://github.com/ifndevsol/splash-steering) sources. `STUDY` denotes the absolute path to this benchmark repository. No server, weights or vectors are needed for the kernel experiment.

## Pin the measured native sources

Do not infer a benchmark revision from a moving branch. Start from the exact [Splash 1.9.2 commit](https://github.com/incoai/splash/commit/9b9c018a3c98277a1c245917b24a96858ec18f5a) in **each** disposable checkout, not a GitHub source archive (`export-ignore` omits development sources). Apply the frozen native measurement delta, not the later release candidate. The delta is for these two benchmark targets only, not a deployable server. Review patches before using them. From the root of a fresh clone of `https://github.com/incoai/splash.git`:

```sh
git checkout --detach 9b9c018a3c98277a1c245917b24a96858ec18f5a
git apply --check "$STUDY/examples/measured-native.patch"
git apply "$STUDY/examples/measured-native.patch"
shasum -a 256 -c --quiet "$STUDY/examples/native-inputs.sha256"
```

This reconstructs the common input files for both studies without relying on an unreleased fork commit. The dated measurements compare bytes within every pair. Later source changes add a persistent warm-up reference, CPU-side size checks and a SIMD-width check at pipeline creation. They are **not** retroactively included in these timings. The shader source is unchanged. For the unmodified measurements, use only the fixed shapes below.

## Kernel measurements

Build the reconstructed sources in one copy. In a separate copy first apply `git apply "$STUDY/examples/old-kernel.patch"` to reconstruct the earlier fused shader. The baseline in **each** binary is the production sequence of individual dispatches. Our runs linked the corresponding steering AIR with the same remaining production AIRs. Do not mix the two metallibs. Use a fresh output directory and AC power. Do not enable shader validation for timing.

```sh
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
make -j4 build/engine-tests/steering-bench build/splash.metallib
# One invocation; repeat for block numbers 0 through 5, alternating which copy goes first.
build/engine-tests/steering-bench build/splash.metallib 20 0 > b0.csv
```

Each block must have one header and 5,200 records. Concatenate in block order with one header using Python, separately per variant, then run `python3 "$STUDY/steering_stats.py" run.csv.gz`. Never pool the discovery sample with confirmation. For the archived data `batch` in `original.csv.gz` and `fusion.csv.gz` means the previous implementation; `private.csv.gz` means the new one. `thermal` is `NSProcessInfo.thermalState` (0 nominal). Compare shape-level summaries, not pooled durations across different workloads. Times will vary.

```python
import gzip
from pathlib import Path
with gzip.open('run.csv.gz', 'xb') as out:
    for i in range(6):
        rows = Path(f'b{i}.csv').read_bytes().splitlines(keepends=True)
        if len(rows) != 5201:
            raise ValueError(f'incomplete block {i}')
        out.writelines(rows[1 if i else 0:])
```

## Focused p99 retest

Start with a **separate** copy at the pinned native inputs above, before either the old-shader or model experiment. The [review delta](examples/review-checks.patch) adds the SIMD-width, extent and persistent byte-reference checks; the [filter](examples/focus.patch) only narrows the case list. These patches have been applied in order and the three resulting sources compared byte for byte with the measurement inputs. For the focused run the filtered benchmark was compiled separately against the candidate library. The filter does not change the Metal code.

```sh
set -e
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
git apply "$STUDY/examples/review-checks.patch"
git apply "$STUDY/examples/focus.patch"
make -j4 build/engine-tests/steering-bench build/splash.metallib
unset MTL_SHADER_VALIDATION
out=$(mktemp -d "${TMPDIR:?}/steering-focus.XXXXXX")
for i in 0 1 2 3 4 5; do
  build/engine-tests/steering-bench build/splash.metallib 500 "$i" > "$out/b$i.csv"
done
cd "$out"
```

Run the Python concatenation snippet above here, replacing `5201` by `4001` for the four cases. Use `python3 -B "$STUDY/tail_stats.py" run.csv.gz`. In each pair the two paths get identical initial bytes. The harness also checks both outputs against the saved warm-up output for 36 stacks; the one-stack warm-up has its own check. Thermal state is sampled after each command, not continuously.

## Full-matrix p99 retest

Start again at the pinned native inputs in a **fresh** copy. Follow the focused recipe above with `review-checks.patch` but **omit `focus.patch`**. Do not apply `old-kernel.patch` or `native-ab.patch`. The full retest used the reviewed harness (SHA-256 `9408d77b67256067133666921f3d5baa62cbcf278c74174997bbba77817eb25b` for `dev/benchmarks/steering_bench.mm`) and the same shader library as the private-storage run. It predates the subsequent change to the host startup timer. The launch arguments remain `500` and block number 0 through 5. Use a separate output directory.

In the concatenation snippet use `130001` lines per block, including one header. Run `python3 -B "$STUDY/tail_stats.py" --full run.csv.gz`. Compare the shape set and timing distributions with [the full retest](data/long-summary.csv), not individual timestamps across machines. The archived run checked for unchanged request counters, an idle server with weights released, normal memory pressure and nominal thermal state before and after each block. Avoid concurrent GPU work. Keep this series separate from both shorter experiments.

## Offline native test

In a **separate reconstructed source tree** (same pinned base and native delta), apply [native-ab.patch](examples/native-ab.patch). This is a measurement-only fork of `decode-profile` and `Steering.cpp`. It enables a forced sequential control only in the experimental binary. Do not install its build. Load local, verified artifacts only. `ROOT` must be a Splash resolved assembly of Qwen4-35B-A3B UD-IQ4_XS with its matching draft, not a path to a single GGUF. `RU_SVEC` and `VERBOSITY_SVEC` must point to separate SVEC0001 files converted from [Cudecnik's pinned release](https://huggingface.co/Cudecnik/Qwen4-35B-A3B-steering-matrix/tree/671ab98d43978f1dc621cb91310d75de6c75a3d2) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), not redistributed here. Verify the original GGUF checksums first. Under `vectors/qwen4-35b-a3b/`, use `lang/ru/` and `verbosity/`, each `prompt-contrast-greedy.allrec.raw.gguf`; convert with the fork's default FFN mask and `--name ru` and `--name verbosity` respectively.

```sh
git apply "$STUDY/examples/native-ab.patch"
make -j4 build/engine-tests/decode-profile build/splash.metallib
export RU_SVEC VERBOSITY_SVEC
# Only on a machine that can safely sustain this budget. Repeat with --prompt chat.
build/engine-tests/decode-profile build/splash.metallib "$ROOT" \
  --max-memory 18038862643 --max-context 4096 --kv-format nvfp4 \
  --step-rows 8 --widths 1 --prompt-tokens 512 --attribute off --census off \
  --experts off --prompt counting --cycles 12 --answer-tokens 128
```

For exact instrumentation isolation we compiled the two patched translation units separately and linked them before `libsplash.a` using the flags and instrumented objects of the above Make target. Keep the matching host-step.metallib beside the main metallib. Each `RUN` row after its marker maps to `data/native.csv` after prepending `workload`; each following `STEP` row maps to `data/native-steps.csv` after prepending workload, block, arm, and the zero-based within-run index. Discard no runs; block −1 is saved but excluded from the summaries. `digest` is the profiler's output-token checksum, not a cryptographic proof. No generation text is archived. The number of retained tokens divided by cycles includes the additional verified token, not pure draft acceptance. `stacks` counts multi-operation graph construction, not GPU completions.

## Input identity (SHA-256)

```text
7a0ae1ce63edff77e8ea00ba292f59b476f79cc3356e3a27435db1e3e4bebebe  dev/benchmarks/decode_profile.mm
1e0a04470f25bd806c82f0c8db942294345146caea76cdb2ab1582964d058dc5  runtime/ops/Steering.cpp
ded1f3d29ff92866940fdd139a6e1ed9d0c6092ee4564a1210cd0eb0d506ab51  dev/benchmarks/steering_bench.mm
ab090713fa5df28221734710b7fe9f02afcbc484853eb9c214c64dc601985608  runtime/metal/kernels/shared/steering.metal
ba2df90cbf0a40eb8d5ff6585b7031dc08866d20b003b870139e5ba753b2df4f  build/splash.metallib
a9ae50894e85c749c87b9e4fbbd183a7a1ed578b003c7d52d3b0dfaa4106d9ec  ru.gguf
0ab67193d8aae63f7e264b6554fdbef77bf6aad562ee9ca39b1af356172e9fdf  verbosity.gguf
2892d0cc50c317116b25c331d74d1c8a398638efa0667379bf60db90d18e76f1  ru.svec
45f1d938ec6d62130d19efd23ffc2e6b9684336c89fd07313e45853189dc9aef  verbosity.svec
```

The archived benchmark is specific to these files and hardware. Rebuilds can differ; retain model provenance and environment when publishing independent runs. Code adapted from [Splash](https://github.com/incoai/splash) and [liuzl's steering implementation](https://github.com/liuzl/splash/commit/e4ee1998d049b170d5251182aa1b7a92605cee31), Apache 2.0. No upstream endorsement.
