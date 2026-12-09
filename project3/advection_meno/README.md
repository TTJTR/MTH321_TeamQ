# Periodic MENO：周期输运统一求解流程

MENO 的**一维周期傅里叶适配版**，包含数据生成、联合监督训练、多种子重复、断点续训、数值基线、预测归档、作图与指标汇总。

## 三个问题，同一个模型

统一方程：`u_t + d_x[a(x)u + beta*u^2/2] = 0`，区域 `[0,1)`，周期边界。

| 问题 | 设置 | 参考对象 |
|---|---|---|
| Core | 常数 `a in [0.5,1.5]`, `beta=0` | 精确平移 |
| Deep | `a=1+alpha*sin(2*pi*x+phase)`, `alpha in [0.1,0.6]`, `beta=0` | 累积质量与特征线坐标变换 |
| Open | `a=1`, `beta in [0.5,1]` | MUSCL/minmod + Godunov 通量 + SSP-RK2 的细网格熵解参考 |

默认将三类轨迹混合，**每个种子从零训练一套同时处理三个问题的权重**。不另做架构规模对照或消融。传统数值基线保留为题目要求的验证。

注意：当前实现仅支持一维空间。高显存不等于自动支持三维、四维或多 GPU。所有正式效果均需在租赁 GPU 上实测。

## 安装与运行

租赁服务器先使用已配置 CUDA 版 PyTorch 的环境，进入本目录：

```bash
python -m pip install -e .
python -m periodic_meno run --config configs/experiment.json --data data/joint --out runs/joint --device cuda
```

`run` 顺序执行：参考解检查和数据生成 -> 公共数值基线 -> 三个种子训练/测试 -> 均值与样本标准差汇总。种子依次使用同一张 GPU。

重跑同一命令会复用已校验数据、恢复未完成种子的已保存 epoch，并跳过已完成的种子。修改配置后使用新输出目录；修改数据配置后还需使用新数据目录。

分步执行：

```bash
python -m periodic_meno prepare --config configs/experiment.json --data data/joint
python -m periodic_meno check --config configs/experiment.json --data data/joint --out runs/check --device cuda
python -m periodic_meno baselines --config configs/experiment.json --data data/joint --out runs/joint
python -m periodic_meno train --config configs/experiment.json --data data/joint --out runs/joint --device cuda
python -m periodic_meno aggregate --config configs/experiment.json --data data/joint --out runs/joint
```

`check` 只做前向和反向，不执行优化器更新。`train --seed 17` 可只运行配置中的某个种子；全部种子完成后再 `aggregate`。`evaluate` 可重新用 `best.pt` 导出测试预测。不要将多个进程同时写入同一个种子目录。

## 默认正式配置

`configs/experiment.json`：

- 模型：32 个正频率、65 个实傅里叶 token，宽度 256，6 层 Transformer，8 个头，共 5,678,850 个参数。
- 数据：512 个空间单元，21 个时间点，`t in [0,1]`。
- 每个问题：训练 1000、验证 100、测试 200 条光滑轨迹；另各 40 条高频和方波挑战轨迹。
- 标签：Open 用 4 倍细网格；生成前额外做加密检查。
- 训练：500 epoch，batch 32，每条轨迹每个 epoch 随机抽一个正时间与 256 个空间点。
- AdamW、warmup/cosine、梯度裁剪、bf16，种子 `[17,42,2026]`。
- 验证集相对 MSE 最小的 checkpoint 用于测试，测试集不参与选优。
- 长期预测：每个问题选固定的 3 条测试轨迹，步长 0.1，连续预测 20 次至 `t=2`。

这是一套可运行的起始配置，**未经过正式训练选优，也不是已测得可达精度的承诺**。大显存可提高 batch、空间查询数或模型宽度/层数，无需切换模型框架。bf16 不可用时将 `training.precision` 改为 `fp16`；CPU 仅允许 `fp32`。

## 模型结构与输入输出

1. 将 `1,u0(x),a(x),beta,t` 编码为正交实傅里叶矩。
2. 全局 Transformer 每层生成重构系数。
3. 局部 MLP 接收周期坐标、查询点处的初始/速度场、系数与时间；逐层注入全局重构与谱导数修正。
4. 全局、局部输出相加。默认 `u0_interpolated(x)+t*correction`，保证 `t=0` 恢复离散初值的周期线性插值。

```python
import torch
from periodic_meno import ModelConfig, PeriodicMENO

model = PeriodicMENO(ModelConfig()).to('cuda')
x = torch.arange(512, device='cuda').float()/512
u0 = (1 + 0.5*torch.sin(2*torch.pi*x))[None]
a = (1 + 0.4*torch.sin(2*torch.pi*x))[None]
prediction = model(u0, x, velocity=a, beta=0.0, time=0.3)  # [B,Q,1]
```

输入采样点为 `j/N`，不重复右端点。`initial` 是 `[B,N]`/`[B,N,1]`；`velocity` 可为常数、逐样本常数或同网格场；`beta,time` 可为标量或 `[B]`。每条样本一次编码对应一个时间。预测坐标支持共享 `[Q]` 或 `[B,Q]`。`N >= 2*modes+1`。

数据与正式指标一律使用**以 `j/N` 为中心的周期单元平均值**。模型离网格输出是这些离散量的连续重构，不应直接当作已验证的精确点值。

模型没有解析平移捷径、PDE 残差损失或内部求解器；也没有硬性保证质量守恒、熵条件与长期稳定性。谱梯度注入只是网络特征，不是 PINN。

## 输出

- `data/joint/manifest.json`：固定划分、配置、数据 SHA256、参考解检查。
- `runs/joint/baselines/`：Upwind/Lax-Wendroff 等必要数值验证与高频 CFL 检查。
- `runs/joint/seed_*/best.pt,last.pt`：最佳权重、模型/优化器/调度器/scaler/RNG 状态。
- `seed_*/history.json,runtime.json`：训练记录、环境与显存。
- `seed_*/evaluation/`：逐轨迹指标 CSV、完整测试预测 NPZ、长期预测及图像。
- `runs/joint/summary.csv,summary.json`：先逐种子汇总测试样本，再计算跨种子均值与标准差，`ddof=1`。

单种子只报告均值，标准差记为 `null`，不伪造为零。确定性数值基线只计算一次。直接查询不同时间与将预测反馈为下一步输入的 rollout 分别记录。

`chunk_size` 主要减少推理显存；训练时拼接所有块仍保留全部计算图，正式训练用查询点采样控制显存。模型训练前未拟合全数据标准化统计，当前物理量范围为 O(1)。

## 本机检查与环境

本机用 `dl`（Python 3.10、PyTorch 2.7.1 CPU）验证，未在本机正式训练 PDE 模型。

```powershell
conda run -n dl python -m pip install --no-deps --no-build-isolation -e .
conda run -n dl python -m unittest discover -s tests -v
conda run -n dl python -m periodic_meno prepare --config configs/pipeline_check.json --data artifacts/pipeline_data
conda run -n dl python -m periodic_meno check --config configs/pipeline_check.json --data artifacts/pipeline_data --out artifacts/pipeline_check --device cpu
```

`pipeline_check.json` 的极小数据用于验证训练入口。测试使用随机合成张量和微型线性网络检查训练器与断点恢复。正式精度来自 RTX 3090 上的运行，见[算法报告与结果](../algorithm_section/README.md)。

更多问题定义、指标解释和限制见 [EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md)；原始来源与改动见 [UPSTREAM.md](UPSTREAM.md)。本项目仅加载自己生成、可信的 checkpoint。
## PDEBench 1D Advection

This external benchmark uses the PDEBench `beta=0.4` simulation subset.
The [Parquet mirror](https://huggingface.co/datasets/erbacher/PDEBench-1D/tree/main/Advection_Sols_beta0.4)
contains 10,000 trajectories on a 256-point periodic grid with 101 source frames
from time 0 to 2. The training configuration uses 21 of those frames at intervals
of 0.1. The archive's `beta=0.4` means linear speed `a=0.4` in this project.
The model's nonlinear coefficient is zero.

The [split index](configs/pdebench_split_indices.json) assigns 8,000 trajectories
to training, 1,000 to validation and 1,000 to testing. All frames from a source
row belong to the same split, fixed by data seed 3212026. The training seeds 17,
42 and 2026 share the split. The validation set selects the checkpoint and the
test set evaluates it.

From this directory, install the optional Parquet reader with
`python -m pip install -e ".[pdebench]"`. Download the five mirror shards and pass
the paths in order from 0 to 4. The preparation command verifies the published
SHA-256 for each file before reading it.

```bash
mkdir -p data/pdebench_raw
for shard in 0 1 2 3 4; do
  curl --fail --location --retry 3 \
    "https://huggingface.co/api/datasets/erbacher/PDEBench-1D/parquet/Advection_Sols_beta0.4/train/${shard}.parquet" \
    --output "data/pdebench_raw/beta0.4-${shard}.parquet"
done
python -m periodic_meno.pdebench data/pdebench_raw/beta0.4-0.parquet data/pdebench_raw/beta0.4-1.parquet data/pdebench_raw/beta0.4-2.parquet data/pdebench_raw/beta0.4-3.parquet data/pdebench_raw/beta0.4-4.parquet
python -m periodic_meno train --config configs/pdebench.json --data data/pdebench_beta04 --out runs/pdebench_beta04 --device cuda
```

The prepared data folder records source row IDs, frame indices and file checksums.
Training reports per-seed test metrics and aggregate mean and sample standard deviation.

## Paper baselines

| Baseline | Comparison | Adaptation to this project |
| --- | --- | --- |
| Periodic MFE-MIONet | The joint Core/Deep/Open experiment. MFE-MIONet is a baseline in [MENO, Table 3](https://arxiv.org/html/2609.27739v1#S4.SS1). | Real Fourier moments encode the two fields. The MLP branches and the periodic space-time trunk combine by elementwise product and summation. |
| Time-conditioned FNO-1D | PDEBench 1D Advection at speed 0.4. FNO is a baseline in [PDEBench, Table 6](https://arxiv.org/html/2210.07182v7#A5). | Four Fourier blocks, 16 complex spectral modes and width 32. The model uses the initial field and target time for the direct prediction protocol. |
| Fourier shift | The same PDEBench test split, with no training. | Translate the periodic Fourier interpolant of the observed initial samples by $at$ and compare to the stored reference frames. |

The learned baselines inherit the corresponding MENO data split, seeds, epochs, optimiser settings, validation selection and error aggregation. Both use the same initial-value output construction as Periodic MENO. Report them as periodic adaptations of the paper baselines.

```bash
python -m periodic_meno train --config configs/joint_mfe_mionet.json --data data/formal --out runs/joint_mfe_mionet --device cuda --no-plots
python -m periodic_meno train --config configs/pdebench_fno.json --data data/pdebench_beta04 --out runs/pdebench_fno --device cuda --no-plots
python -m periodic_meno baselines --config configs/pdebench.json --data data/pdebench_beta04 --out runs/pdebench_classic --device cpu
```

When the seeds run as separate Slurm tasks, use `aggregate` with the same configuration, data and output arguments after all three seeds finish. The runner checks their configuration and data fingerprints before combining results.
