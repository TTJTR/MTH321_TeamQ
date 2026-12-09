# Project 3 · 周期平流算法部分

本目录覆盖题目 3 的常速周期平流（Core）、守恒变速输运（Deep）和非线性输运（Open），以及 Periodic MENO 与论文基线的对比。英文算法正文可直接合并进小组报告。

## 交付文件

| 文件 | 用途 |
|---|---|
| [Algorithm.pdf](Algorithm.pdf) | 完整阅读版，附录收录图 6–9 |
| [algorithm_section.tex](algorithm_section.tex) | 合并进小组报告的正文，图表以本目录为相对路径 |
| [Algorithm.tex](Algorithm.tex) | 独立编译入口 |
| [run_all.py](run_all.py) | 重跑 CPU 数值实验和自动检查，再生成图表 |
| [make_figures.py](make_figures.py) | 读已有 CSV，重绘 PNG/PDF 和生成 LaTeX 表 |
| [paper_baseline_tables.py](paper_baseline_tables.py) | 检查数据指纹和种子统计，再从归档结果重建比较表 |
| [论文基线对比 CSV](results/paper_baseline_comparison.csv) | 光滑、高频、方波、滚动预测及 PDEBench 的相对误差 |
| [原始汇总与数据清单](input/paper_baselines/) | 每个训练种子的相对误差、汇总统计，以及数据配置和 SHA-256 |
| [results](results/) | 逐网格、逐时间步的数值结果，及运行状态 |
| [figures](figures/) | 九张英文图，每张提供 PNG 与 PDF |
| [Additional_Figures.pdf](Additional_Figures.pdf) | 图 6–9 的独立图册及英文图注 |
| [additional_figures_section.tex](additional_figures_section.tex) | 可合并的补充图与英文图注 |
| [tables](tables/) | 从结果自动生成的 LaTeX 表 |

## 题面要求和对应证据

| 内容 | 实验与数据 |
|---|---|
| **Core 波形与收敛** | 在 C=0.5、T=0.25 下比较 Upwind 与 Lax–Wendroff。使用光滑周期峰和方波、五组网格。输出质量、离散总变差、L¹、L²、L∞、首谐波位移、峰谷差变化、波前宽度与过冲。见 [core_errors.csv](results/core_errors.csv) 和图 1–2。 |
| **Core 稳定与独立加密** | 高模态对比 C=0.5、1、1.05，验证实测幅值与 Fourier 放大因子。另检查正负速度下的精确整格平移，分开测空间误差、固定空间网格上的时间误差和固定 CFL 下的总误差。见图 3 和 [separated_refinement.csv](results/separated_refinement.csv)。 |
| **Deep 守恒变速输运** | 四网格比较保守上风与特征线参考解，特征线坐标表单独加密。见图 4 和 [extensions_errors.csv](results/extensions_errors.csv)。 |
| **Open 非线性输运** | 四网格比较一阶 Godunov 与细网格 MUSCL–Godunov，检查参考解加密和冲击形成后的波前位置。见图 4 和 [extensions_errors.csv](results/extensions_errors.csv)。 |
| **MENO 及 PDEBench** | 图 5 和表 2 汇总两次已有训练。联合训练以项目中期报告 2.1 节记载的精度为准，摘取表见 [meno_joint_report_extract.csv](input/meno_joint_report_extract.csv)。PDEBench 直接读取 HPC 作业 3255757 的 [summary.csv 副本](input/meno_pdebench_summary.csv)。误差棒是三个种子的样本标准差。 |

Core 的参考和数值结果都是**单元平均值**。方波结果应结合 L¹、波形和物理过渡宽度解读。C=1 的整步精确平移用于校验实现。波形保真度和收敛采用 C=0.5。Open 的激波位置对称性校验对应正文给定的正弦初值。

## 论文基线对比

**三题联合训练**使用 3,000 / 300 / 600 条光滑训练、验证和测试轨迹，512 个空间单元，每个种子训练 500 轮。表中是每题 200 条光滑测试轨迹直接预测到 $t=1$ 的相对 $L^2$ 误差。MFE-MIONet 保留原方法的多输入分支与逐元素乘积聚合，并用实傅里叶基适配周期问题。 [MENO 论文表 3](https://arxiv.org/html/2609.27739v1#S4.SS1) · [MENO 汇总](input/paper_baselines/joint_meno.json) · [MFE-MIONet 汇总](input/paper_baselines/joint_mfe_mionet.json)

| 问题 | Periodic MENO | Periodic MFE-MIONet |
|---|---:|---:|
| Core | 0.64 ± 0.06% | 11.96 ± 0.06% |
| Deep | 0.95 ± 0.01% | 9.92 ± 0.10% |
| Open | 3.21 ± 0.18% | 8.78 ± 0.17% |

高频和方波各有每题 40 条测试轨迹，直接预测到 $t=1$。20 步滚动从每题三条固定光滑轨迹开始，步长为 0.1，预测到 $t=2$。MFE-MIONet 在 Deep 方波和 Open 滚动上的终点误差较低，分别为 62.57% 和 8.84%，MENO 分别为 88.42% 和 10.65%。 [完整分组对比](results/paper_baseline_comparison.csv)

**PDEBench**使用 $a=0.4$ 的一维平流仿真，256 个空间采样点，按整条轨迹划分为 8,000 / 1,000 / 1,000。两个学习模型各训练 100 轮，从初始场直接预测指定的时刻。FNO-1D 在 PDEBench 的 Fourier 层架构上加入目标时刻作为输入。傅里叶平移使用已知速度平移初始场的周期插值，不需要训练。 [PDEBench 官方基线](https://github.com/pdebench/PDEBench/blob/main/pdebench/models/run_forward_1D.sh#L320) · [MENO 汇总](input/paper_baselines/pdebench_meno.json) · [FNO 汇总](input/paper_baselines/pdebench_fno.json) · [傅里叶平移汇总](input/paper_baselines/pdebench_fourier_shift.json)

| 方法 | $t=2$ 相对 $L^2$ 误差 | 20 个正时间点平均误差 |
|---|---:|---:|
| Periodic MENO | 5.07 ± 0.38% | 5.44 ± 0.14% |
| FNO-1D | 5.19 ± 0.86% | 6.16 ± 1.03% |
| 傅里叶平移 | 0.346% | 0.215% |

学习模型共用种子 17、42、2026 和相同测试划分。先对每个种子的轨迹误差取均值，再算三个种子均值的样本标准差。表中 ± 后的数值单位为百分点。各结果来源依次是联合 MENO `3208316`、联合 MFE-MIONet `3309931`、PDEBench MENO `3255757` 和 FNO-1D `3309932`。数值保留位数由比较表生成脚本统一处理。 [联合数据清单](input/paper_baselines/joint_data_manifest.json) · [PDEBench 数据清单](input/paper_baselines/pdebench_data_manifest.json) · [固定划分索引](../advection_meno/configs/pdebench_split_indices.json)

## 补充图的口径

| 图 | 数据及处理 |
|---|---|
| 图 6 · Core 波形诊断 | 读取 [core_errors.csv](results/core_errors.csv)。平滑峰报告首谐波有符号位移和峰谷差变化。方波报告周期总变差及超出参考最大值的过冲。 |
| 图 7 · 方波时空图 | 读取 [core_pulse_history.csv](results/core_pulse_history.csv)。200 个单元、C=0.5、101 个包括初值的整步快照，误差为数值减参考。两个误差面板使用同一色标。 |
| 图 8 · 参考解与激波位置 | 读取 [extensions_errors.csv](results/extensions_errors.csv)。前两面板分别比较传统求解误差和加密参考的变化。Open 激波定位采用周期距离，半个网格宽度用于说明本算例的分辨率。 |
| 图 9 · MENO 滚动预测 | 使用中期报告 2.1、2.3 节的终点相对 L² 和[质量漂移](input/meno_rollout_mass_report_extract.csv)。每个问题为 3 条固定光滑轨迹，柱为 3 个种子均值，误差棒为种子间样本标准差。 |

补充图使用数值程序输出和已存训练结果。用 `pdflatex Additional_Figures.tex` 可单独编译图册。

## 用归档结果重建报告

从仓库的 `project3/` 目录执行。`run_all.py` 用 CPU 和 float64 重跑传统数值实验，从归档数据重绘 MENO 图表。论文基线的 CSV 和 LaTeX 表由 `paper_baseline_tables.py` 从原始汇总生成。

```powershell
conda activate dl
python -m pip install -e ./advection_meno
python -B -m unittest discover -s advection_meno/tests -v
python -B algorithm_section/run_all.py
python -B algorithm_section/paper_baseline_tables.py
Push-Location algorithm_section
pdflatex -interaction=nonstopmode -halt-on-error Algorithm.tex
pdflatex -interaction=nonstopmode -halt-on-error Algorithm.tex
Pop-Location
```

数值运行状态见 [run_status.json](results/run_status.json)。组员的独立验证见 [Project 3 测试记录](../test/README.md)。

## 从数据重训学习基线

进入 `project3/advection_meno/`，使用支持 CUDA 的 PyTorch 环境。先生成合成数据；PDEBench 使用五个固定校验和的 Parquet 分片，下载与准备命令见[模型 README](../advection_meno/README.md#pdebench-1d-advection)。

```bash
python -m periodic_meno prepare --config configs/experiment.json --data data/formal
python -m periodic_meno train --config configs/experiment.json --data data/formal --out runs/formal --device cuda --no-plots
python -m periodic_meno train --config configs/joint_mfe_mionet.json --data data/formal --out runs/joint_mfe_mionet --device cuda --no-plots
python -m periodic_meno train --config configs/pdebench.json --data data/pdebench_beta04 --out runs/pdebench_beta04 --device cuda --no-plots
python -m periodic_meno train --config configs/pdebench_fno.json --data data/pdebench_beta04 --out runs/pdebench_fno --device cuda --no-plots
python -m periodic_meno baselines --config configs/pdebench.json --data data/pdebench_beta04 --out runs/pdebench_classic --device cpu
```

GPU 训练可用 [Slurm 数组脚本](../advection_meno/hpc/operator_baseline.sbatch) 按种子并行。提交前先创建 `logs/`，并为所在集群指定账户、分区和 GPU 类型。以联合基线为例：

```bash
mkdir -p logs
sbatch hpc/operator_baseline.sbatch configs/joint_mfe_mionet.json data/formal runs/joint_mfe_mionet "$(command -v python)"
# Wait for every array task to complete before aggregating.
python -m periodic_meno aggregate --config configs/joint_mfe_mionet.json --data data/formal --out runs/joint_mfe_mionet
```

将新运行的 `summary.json` 和经典对照的 `baselines/metrics.json` 放入[归档输入目录](input/paper_baselines/)的对应文件名，即可重建比较表。
