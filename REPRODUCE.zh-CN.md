# 复现 steering 测量结果

[English](REPRODUCE.md) · [Русский](REPRODUCE.ru.md) · 简体中文 · [概览](README.zh-CN.md)

请先执行[离线检查](STEERING.zh-CN.md)。实际运行下列命令需要一台兼容且空闲的 Apple Silicon Mac、Xcode 和 Metal 4。**切勿给正在提供服务的工作副本打补丁。** 请使用彼此独立、用完即可删除的 [Splash Steering](https://github.com/ifndevsol/splash-steering) 源码副本。`STUDY` 表示本基准测试仓库的绝对路径。内核实验不需要服务器、权重或向量。

## 固定测量所用的原生源码版本

不要根据不断更新的分支推断基准测试所用的版本。**每个**临时工作副本都必须从指定的 [Splash 1.9.2 提交](https://github.com/incoai/splash/commit/9b9c018a3c98277a1c245917b24a96858ec18f5a) 开始。不要使用 GitHub 源码压缩包，因为 `export-ignore` 会排除开发用源码。请应用测量时固定下来的原生代码补丁，不要使用后来的候选发布版。这组改动仅供这两个基准测试目标使用，不能用来部署服务器。使用前请审阅补丁。在刚克隆的 `https://github.com/incoai/splash.git` 根目录中执行：

```sh
git checkout --detach 9b9c018a3c98277a1c245917b24a96858ec18f5a
git apply --check "$STUDY/examples/measured-native.patch"
git apply "$STUDY/examples/measured-native.patch"
shasum -a 256 -c --quiet "$STUDY/examples/native-inputs.sha256"
```

这样就能还原两项研究共用的输入文件，无需依赖分支仓库中尚未发布的提交。在所标日期进行的测量中，每一对结果都做了逐字节比较。后续源码改动增加了持续保留的预热参考结果、CPU 端的大小检查，以及创建管线时的 SIMD 宽度检查。这些改动**未**追溯计入本次计时。着色器源码没有变化。要原样复现测量，请只使用下列固定的形状配置。

## 内核测量

在一个副本中构建还原后的源码。在另一个独立副本中，先执行 `git apply "$STUDY/examples/old-kernel.patch"` 还原早期的融合着色器，再构建。**两个**可执行文件都以生产环境中依次单独调度各内核的流程为基线。我们在测试时将各自的 steering AIR 与同一组其余生产版 AIR 文件链接。不要混用两个 metallib。请使用新建的输出目录，并接通交流电源。计时时不要启用着色器验证。

```sh
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
make -j4 build/engine-tests/steering-bench build/splash.metallib
# 此处为单次调用。对编号 0 到 5 的各块重复执行，每块轮换先运行的副本。
build/engine-tests/steering-bench build/splash.metallib 20 0 > b0.csv
```

每块必须有一行表头和 5,200 条记录。用 Python 按块编号顺序分别合并每个版本的数据，只保留一行表头，然后运行 `python3 "$STUDY/steering_stats.py" run.csv.gz`。切勿将探索性样本与验证性样本合并。在归档数据中，`original.csv.gz` 和 `fusion.csv.gz` 里的 `batch` 表示旧实现，`private.csv.gz` 对应新实现。`thermal` 记录的是 `NSProcessInfo.thermalState`（0 表示正常）。请按形状比较汇总结果，不要把不同工作负载的耗时混在一起。实际耗时会有波动。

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

## 针对选定用例复测 p99

从**单独的**副本开始，使用上文固定的原生输入文件，保持在旧着色器实验和模型实验之前的状态。[审查补丁](examples/review-checks.patch) 增加了 SIMD 宽度检查、尺寸检查，以及与保留的参考结果逐字节比对的检查。[筛选补丁](examples/focus.patch) 仅缩小用例范围。我们已依次应用这两个补丁，并将得到的三个源文件与测量时的输入文件逐字节比对。针对选定用例的测试使用候选版库单独编译了筛选后的基准测试程序。筛选补丁不改变 Metal 代码。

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

在此目录执行上文合并数据的 Python 代码，将 `5201` 改为 `4001`，以对应这四个用例。运行 `python3 -B "$STUDY/tail_stats.py" run.csv.gz`。每一对测试中，两条执行路径收到的初始字节完全相同。对于 36 个栈的情况，测试程序还会将两条路径的输出分别与保存的预热输出进行比较；单栈预热另有检查。热状态在每条命令结束后采样，并非连续监测。

## 在完整矩阵上复测 p99

重新从**全新**副本中的固定原生输入文件开始。按上文选定用例的步骤操作，应用 `review-checks.patch`，但**跳过 `focus.patch`**。不要应用 `old-kernel.patch` 或 `native-ab.patch`。完整复测使用了经过审查的测试程序（`dev/benchmarks/steering_bench.mm` 的 SHA-256 为 `9408d77b67256067133666921f3d5baa62cbcf278c74174997bbba77817eb25b`），着色器库与私有存储测试所用的相同。复测时尚未修改主机端的启动计时器。启动参数仍为 `500` 和 0 到 5 的块编号。请使用单独的输出目录。

在合并代码中将每块行数设为 `130001`，其中包括一行表头。运行 `python3 -B "$STUDY/tail_stats.py" --full run.csv.gz`。请与[完整复测结果](data/long-summary.csv)比较形状集合和耗时分布，不要跨机器比较单个时间戳。归档测试在每块开始前和结束后都检查了以下条件：请求计数器没有变化，服务器空闲且已释放权重，内存压力和热状态均正常。避免同时运行其他 GPU 任务。请将这组数据与两次较短实验的数据分开。

## 原生代码离线测试

在**单独还原的源码树**中（使用同一固定基线和原生代码补丁）应用 [native-ab.patch](examples/native-ab.patch)。这是 `decode-profile` 和 `Steering.cpp` 仅用于测量的修改版，只允许在实验用可执行文件中强制启用串行对照模式。不要安装此构建产物。只加载本地已验证的文件。`ROOT` 必须指向由 Splash 解析得到的 Qwen4-35B-A3B UD-IQ4_XS 模型组合，其中包含配套的草稿模型，不能指向单个 GGUF 文件。`RU_SVEC` 和 `VERBOSITY_SVEC` 必须分别指向从 [Cudecnik 的指定发布版本](https://huggingface.co/Cudecnik/Qwen4-35B-A3B-steering-matrix/tree/671ab98d43978f1dc621cb91310d75de6c75a3d2)（[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)）转换得到的两个不同的 SVEC0001 文件。本仓库不再分发这些文件。请先核对原始 GGUF 的校验和。在 `vectors/qwen4-35b-a3b/` 下，分别取 `lang/ru/` 和 `verbosity/` 目录中的 `prompt-contrast-greedy.allrec.raw.gguf` 文件。转换时使用该分支仓库的默认 FFN 掩码，参数分别为 `--name ru` 和 `--name verbosity`。

```sh
git apply "$STUDY/examples/native-ab.patch"
make -j4 build/engine-tests/decode-profile build/splash.metallib
export RU_SVEC VERBOSITY_SVEC
# 仅在能安全承受此内存预算的机器上执行。再用 --prompt chat 重复一次。
build/engine-tests/decode-profile build/splash.metallib "$ROOT" \
  --max-memory 18038862643 --max-context 4096 --kv-format nvfp4 \
  --step-rows 8 --widths 1 --prompt-tokens 512 --attribute off --census off \
  --experts off --prompt counting --cycles 12 --answer-tokens 128
```

为精确隔离插桩，我们分别编译了两个打过补丁的编译单元，并在链接时将它们放在 `libsplash.a` 之前，使用上述 Make 目标的编译选项和已插桩的目标文件。请将配套的 host-step.metallib 放在主 metallib 旁边。取每行 `RUN` 标记后的数据，在开头加上 `workload`，即对应 `data/native.csv` 中的一行。对随后每行 `STEP` 的数据，在开头依次加上工作负载、块编号、实验组别和本次运行内从零开始的索引，即对应 `data/native-steps.csv` 中的一行。不要丢弃任何一次运行；块 −1 也要保存，但不计入汇总。`digest` 是分析器计算的输出 token 校验和，不是密码学证明。生成的文本不归档。保留的 token 数除以周期数所得的值包含额外验证通过的 token，不能单独反映草稿 token 的接受情况。`stacks` 统计的是多操作计算图的构建次数，而非 GPU 完成执行的次数。

## 输入文件校验值（SHA-256）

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

归档的基准测试结果仅适用于这些文件和硬件。重新构建的结果可能不同；发布独立测试结果时请保留模型来源和环境信息。代码改编自 [Splash](https://github.com/incoai/splash) 和 [liuzl 的 steering 实现](https://github.com/liuzl/splash/commit/e4ee1998d049b170d5251182aa1b7a92605cee31)，采用 Apache 2.0 许可证。上游项目未为本研究背书。
