# Apple 芯片上的 Splash · M5 Pro

[English](README.md) · [Русский](README.ru.md) · 简体中文

**独立研究：** [Metal 激活引导：新旧实现对比及完整模型的实测结果](STEERING.zh-CN.md)。

**上一个请求会影响下一个请求的速度。** 在回答 UART/DMA 问题后，模型第一次执行计数任务时的解码速度比暂停后慢 18.03%（四组配对变化的中位数）。专家缓存未命中次数大幅增加。紧接着再计数一次，差距就基本消失了。这是人为设计的对照实验，不能据此估算日常聊天速度，也不代表能获得同等幅度的加速。

## 复现表格

在项目根目录执行以下命令，只需要 Python 3.9+ 标准库。无需网络、服务器、模型权重、GPU 或 Apple 开发工具。测试会根据 [SHA256SUMS](SHA256SUMS) 校验原始数据和示例，并将输出与英文和俄文 README 中的表格进行比较。

```sh
python3 -B analyze.py
python3 -B test_analysis.py
```

这里复现的是**数据分析**，不会重新运行推理。实验使用的是 **Splash 1.9.2 的修改版**，并非原版。仓库不提供当时的构建产物、模型文件或针对该机器编写的采集工具。测试使用一台接通电源的 Apple M5 Pro，配备 16 核 GPU 和 24 GB 内存。模型为 Qwen4-35B-A3B UD-IQ4_XS，共有 10,240 个专家和 6,676 个驻留槽位。DFlash2 未修改，`verify_rows=auto`。请勿将结果直接套用到其他内存预算、构建版本或工作负载上。

## 实验流程

- **输入。** 使用[原始测试输入](data/fixtures.json)：`count` 通过 `/v1/completions` 发送，俄语 `text` 通过 `/v1/chat/completions` 发送。每个请求都合并 `common`、服务端模型 ID 和新的 `cache_salt`。随机种子为 11，温度为 0，显式设置 `steering: {}`，输出 384 个 token，忽略 EOS。只运行一个服务器实例，采集检查未发现并发请求或命中缓存的提示词 token。盐值可以隔离前缀复用，但不会清空驻留的专家。请求结束后，服务器报告温度状态正常、内存压力处于警告级别，没有报告时钟频率。
- **渲染对照。** 先用 `text:A`、`count:A` 预热（首次请求时恢复权重）。A 只运行计时器，B 在同一辅助程序中额外执行 1920×1080 离屏渲染。区组顺序为 `text:ABBA count:BAAB text:BAAB count:ABBA count:ABBA text:BAAB count:BAAB text:ABBA`。每个区组内将相邻样本配对。`repeat` 仅保留两个请求各自的前一个请求均为计数的样本对。所有计数输出的 SHA-256 相同，渲染实验中正式测量的 16 个文本输出各不相同。自适应验证可能改变每次响应所需的计算量。测量区间有重叠，既不能据此断定渲染降低了性能，也不能排除更强的资源争用会产生影响。
- **任务切换对照。** 独立读取测试结束后，先运行一次计数，再关闭渲染，按 `TP PT PT TP` 顺序执行。T：文本请求 → 计数 T1 → 计数 T2。P：休眠，时长等于最近一次文本请求的完整采集时长 → 计数 P1 → 计数 P2。未测量实际唤醒时间。一次 T1 用了 49 个周期，因此未计入仅比较 48 个周期的统计。在这 16 次计数解码中，没有读取新的 PLE 表行。专家换入换出可能是原因之一，但调度器的历史状态也发生了变化。实验没有测试任何缓存淘汰策略。

## 结果

除跟踪数据的比值采用中位数 [p10, p90] 外，均报告中位数 [最小值, 最大值]。切换实验中每行汇总四次观测。Δ 先对每一对样本计算 `100 × (numerator / denominator − 1)`，再取中位数，并非两个中位数之比。`tok/s` 是服务端解码吞吐量，不是客户端吞吐量。`minus-host` 是假设扣除主机独占时间后估算的 tok/s。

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

## 如何解读原始数据

- [requests.csv](data/requests.csv) 保留采集顺序，包括预热、初始计数和触发切换的文本请求。`prompt` 和 `output` 为 token 数；`hash` 对 UTF-8 编码的输出计算，仓库不含输出原文。`rate` 和 `tpc` 分别记录每秒和每周期的 token 数。`ms` 和 `gpu_ms` 分别为解码实际耗时与 GPU 计数器的差值。`ms_cycle` 为实际耗时（毫秒）除以调度器的解码批次数。客户端的 `wall` 以秒计，包含预填充。`frame_pct` 为渲染 GPU 时间区间之和除以辅助程序运行时间再乘以 100，不是 GPU 利用率。
- 仅切换实验记录的 `prefill_*` 和 `decode_*` 是计数器差值。`read` 统计对非驻留专家的查找次数，包括重复查找；`read_bytes` 包含预读，不能当作 SSD 的物理读取量。字节数除以 2²⁰ 再除以周期数，即为 MiB/cycle。`work` 是主机工作时间（毫秒），可能与 GPU 执行重叠。`table` 是读取的行数，各阶段的 `wall` 以毫秒计。缺失字段表示未测量，而非零。
- [cycles.csv.gz](data/cycles.csv.gz) 来自较早的一次独立性能分析，包含四次对齐的运行，每次 1,024 个周期。每个周期记录行数、token 数、实际耗时、GPU 用时、仅主机用时（均为毫秒）和专家读取字节数。每周期有 41 个主机步骤，共保留 83 个缓冲区时长（每步的 `before` 和 `beside`，以及最后的 `after`），用结束时间减去开始时间，四舍五入到纳秒。不包含绝对时间戳或进程标识。每个位置不一定对应单个内核。对每个时间窗口，选出第 0 次运行中时长中位数超过 50 µs 的位置，将各次运行在该位置的中位数除以对应基准值，排序后取索引 `floor((n−1)p)`。`>1×` 表示耗时增加的位置数。普遍变慢不能定位到某个着色器，也不能证明发生了降频。吞吐量为 token 总数除以实际耗时总和（秒）；扣除 `host_only` 的估算假设其他条件不变。
- [read.csv](data/read.csv)：负索引对应四次预热，随后正式测量 20 次。每个缓冲区读取 128 MiB × 32，并由 CPU 执行异或校验。以十进制 GB/s 表示的结果是逻辑顺序读取带宽，不是模型的实际 DRAM 流量，也不是吞吐量上限。

## 可选的 macOS 示例

以下命令只编译，不运行，需要 Xcode SDK。[render.mm](examples/render.mm) 从标准输入接收 A 或 B，输入 S 停止本次测量，在两次测量之间输入 Q 退出。[read.mm](examples/read.mm) 是独立的微基准测试。两个示例运行时都使用 Metal 并即时编译着色器。分析脚本不会调用它们。

```sh
out=$(mktemp -d) || exit 1
for name in read render; do
  xcrun -sdk macosx clang++ -std=c++20 -O2 -Wall -Werror -fobjc-arc \
    -framework Foundation -framework Metal "examples/$name.mm" -o "$out/$name" || exit 1
done
```

许可协议见 [LICENSE](LICENSE)。

## 引擎与测试输入

[激活引导研究](STEERING.zh-CN.md) 比较了 [Splash Steering](https://github.com/ifndevsol/splash-steering) 中应用向量的两种方式。仓库不分发模型权重或向量。

[Splash 1.9.2 — Inco AI 及贡献者](https://github.com/incoai/splash/tree/1.9.2) · [SVEC0001 / liuzl](https://github.com/liuzl/splash/commit/e4ee1998d049b170d5251182aa1b7a92605cee31) · [Cudecnik 的测试向量](https://huggingface.co/Cudecnik/Qwen4-35B-A3B-steering-matrix/tree/671ab98d43978f1dc621cb91310d75de6c75a3d2) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/))

## 许可与署名

代码采用 [Apache 2.0](LICENSE) 许可。再分发时请保留适用的[声明](NOTICE)。
报告（README*、STEERING*、REPRODUCE.md）和 `data/` 采用 [CC BY 4.0](LICENSE-CC-BY-4.0) 许可。分享时请注明作者，附上原始来源和许可协议的链接，并说明所做的修改。

[ifndevsol — Splash on Apple Silicon: M5 Pro benchmarks](https://github.com/ifndevsol/splash-apple-silicon-benchmarks) · [CITATION.cff](CITATION.cff)
