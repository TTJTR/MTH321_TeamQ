# Project 3 · Periodic advection validation

Verification lead **marek_17**. See the [2026-12-02 test record](VALIDATION_RUN_2026-12-02.md) for the pinned baseline, measured results, thresholds, limitations and defect reproductions.

## Run the checks

Start in `project3/` with Python 3.10+ and an environment for the repository's CPU dependencies. The examples use PowerShell. Choose a new scratch directory for each run.

```powershell
python -m pip install -e ./advection_meno
$scratch = Join-Path ([IO.Path]::GetTempPath()) ("mth321-p3-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $scratch | Out-Null
$env:MPLBACKEND = 'Agg'
$env:OMP_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'

python -B -m unittest discover -s advection_meno/tests -v
python -B test/validate_periodic.py --output "$scratch/periodic_validation.csv"
python -B test/validate_refinement.py --out "$scratch"
python -B test/validate_open.py --csv "$scratch/open_validation.csv"
python -B test/verify_meno.py
```

The first command after setup runs the stock unit suite. The independent classical checks call the installed production stepper and baselines. The last command audits the committed MENO aggregates and documented PDEBench split. [results/](results/) contains the small measured records. Elapsed time may vary between runs and hosts.

## Reproduce the full algorithm driver

Use a separate copy to preserve all tracked tables and figures. Continue from the same shell and `project3/` directory.

```powershell
$root = git rev-parse --show-toplevel
$stock = Join-Path $scratch 'stock'
$tar = Join-Path $scratch 'stock.tar'
New-Item -ItemType Directory -Path $stock | Out-Null
git -C $root archive --format=tar --output=$tar HEAD project3/README.md project3/advection_meno project3/algorithm_section/run_all.py project3/algorithm_section/make_figures.py project3/algorithm_section/input
tar -xf $tar -C $stock
Push-Location (Join-Path $stock 'project3')
python -B algorithm_section/run_all.py
Pop-Location
python -B test/compare_stock.py "$stock/project3/algorithm_section" --csv "$scratch/stock_reproduction.csv"
```

The driver runs the numerical experiments and regenerates nine figures. MENO panels use the three archived inputs in `algorithm_section/input/`. The comparison checks the numerical CSVs within absolute/relative tolerance, byte identity for archived inputs, LaTeX table text, and the presence and format of the regenerated figures.

## Reproduce the fresh MENO CPU smoke run

The bundled `pipeline_check.json` runs a three-seed, two-epoch smoke test on small synthetic data. Continue from `project3/` using a new `$scratch`. The `check` command exercises forward and backward passes. The `run` command fits and tests models. The independent verifier uses raw predictions and generated data to check metric aggregation, exact Core labels and split isolation.

```powershell
$config = 'advection_meno/configs/pipeline_check.json'
python -B -m periodic_meno prepare --config $config --data "$scratch/meno-data"
python -B -m periodic_meno check --config $config --data "$scratch/meno-data" --out "$scratch/meno-check" --device cpu
python -B -m periodic_meno run --config $config --data "$scratch/meno-data" --out "$scratch/meno-run" --device cpu --no-plots
python -B test/verify_meno.py --data "$scratch/meno-data" --run "$scratch/meno-run" --csv "$scratch/meno_smoke_2026-12-02.csv"
```

See the [MENO project guide](../advection_meno/README.md) for its full training and benchmark configurations.
