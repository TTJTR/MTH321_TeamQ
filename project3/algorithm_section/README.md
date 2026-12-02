# Project 3 · 周期平流算法部分

本目录延续前两个项目的交付方式，包含可合并的英文算法正文、独立 PDF、可复现代码、CSV 和论文用图。

## 交付文件

| 文件 | 用途 |
|---|---|
| [Algorithm.pdf](Algorithm.pdf) | 完整阅读版，附录收录图 6–9 |
| [algorithm_section.tex](algorithm_section.tex) | 合并进小组报告的正文，图表以本目录为相对路径 |
| [Algorithm.tex](Algorithm.tex) | 独立编译入口 |
| [run_all.py](run_all.py) | 重跑 CPU 数值实验和自动检查，再生成图表 |
| [make_figures.py](make_figures.py) | 读已有 CSV，重绘 PNG/PDF 和生成 LaTeX 表 |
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

## 补充图的口径

| 图 | 数据及处理 |
|---|---|
| 图 6 · Core 波形诊断 | 读取 [core_errors.csv](results/core_errors.csv)。平滑峰报告首谐波有符号位移和峰谷差变化。方波报告周期总变差及超出参考最大值的过冲。 |
| 图 7 · 方波时空图 | 读取 [core_pulse_history.csv](results/core_pulse_history.csv)。200 个单元、C=0.5、101 个包括初值的整步快照，误差为数值减参考。两个误差面板使用同一色标。 |
| 图 8 · 参考解与激波位置 | 读取 [extensions_errors.csv](results/extensions_errors.csv)。前两面板分别比较传统求解误差和加密参考的变化。Open 激波定位采用周期距离，半个网格宽度用于说明本算例的分辨率。 |
| 图 9 · MENO 滚动预测 | 使用中期报告 2.1、2.3 节的终点相对 L² 和[质量漂移](input/meno_rollout_mass_report_extract.csv)。每个问题为 3 条固定光滑轨迹，柱为 3 个种子均值，误差棒为种子间样本标准差。 |

补充图使用数值程序输出和已存训练结果。用 `pdflatex Additional_Figures.tex` 可单独编译图册。

## 一键复现

在已有的 `dl` 环境中进入本目录。源码复用同一 Project3 中相邻 `advection_meno/periodic_meno/` 的数值格式和误差计算。

```powershell
conda activate dl
python -B run_all.py
pdflatex -interaction=nonstopmode -halt-on-error Algorithm.tex
pdflatex -interaction=nonstopmode -halt-on-error Algorithm.tex
```

运行状态见 [run_status.json](results/run_status.json)。数值实验使用 CPU 和 float64。MENO 图表使用保存的训练结果，重绘不需要 GPU。
