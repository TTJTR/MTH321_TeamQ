# Project 3 · Periodic advection validation

Verification lead **marek_17**. See the [2026-12-02 test record](VALIDATION_RUN_2026-12-02.md) for the pinned baseline, measured results, thresholds, limitations and defect reproductions.

## One-command verification

From `project3/`, follow the [environment setup](../README.md#quick-start) and run

```bash
python code/run_all.py --test
```

This includes the original 18 tests and six regression tests, followed by
the independent checks below. The two failures in the historical validation
record concern descending output times and invalid metric inputs. The
current time-marching solvers and diagnostic function reject these inputs.
The report and dated evidence describe the version originally tested.

## Save individual check results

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

## Compare a clean rerun with the supplied evidence

Start in the original `project3/` directory. This PowerShell example works
after extracting the ZIP and needs no Git metadata. Use the environment
from the quick start. Keep the reference copy unchanged.

```powershell
$scratch = Join-Path ([IO.Path]::GetTempPath()) ("teamq-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $scratch | Out-Null
$stock = Join-Path $scratch 'project3'
Copy-Item -LiteralPath (Get-Location).Path -Destination $stock -Recurse
python -B "$stock/code/run_all.py"
python -B test/compare_stock.py "$stock/algorithm_section" --full --csv "$scratch/comparison.csv"
```

The full comparison checks eight numerical CSVs, the paper-baseline CSV,
all four report table files, archived inputs, five support CSVs and the
figure names and formats. It also checks the shared PDFs are copied intact.
It does not compare PDF pixels or wall-clock times. The default comparison
without `--full` supports the standalone `algorithm_section/run_all.py` workflow.
Use separate copies for reference and rerun.

## Reproduce the fresh MENO CPU smoke run

The bundled `pipeline_check.json` runs a three-seed, two-epoch smoke test on small synthetic data. Continue from `project3/` using a new `$scratch` as defined above. The `check` command exercises forward and backward passes. The `run` command fits and tests models. The independent verifier uses raw predictions and generated data to check metric aggregation, exact Core labels and split isolation.

```powershell
$config = 'advection_meno/configs/pipeline_check.json'
python -B -m periodic_meno prepare --config $config --data "$scratch/meno-data"
python -B -m periodic_meno check --config $config --data "$scratch/meno-data" --out "$scratch/meno-check" --device cpu
python -B -m periodic_meno run --config $config --data "$scratch/meno-data" --out "$scratch/meno-run" --device cpu --no-plots
python -B test/verify_meno.py --data "$scratch/meno-data" --run "$scratch/meno-run" --csv "$scratch/meno_smoke_2026-12-02.csv"
```

See the [MENO project guide](../advection_meno/README.md) for its full training and benchmark configurations.
