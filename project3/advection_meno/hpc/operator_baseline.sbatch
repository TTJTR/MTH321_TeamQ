#!/bin/bash
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=02:30:00
#SBATCH --array=0-2
#SBATCH --output=logs/%x-%A_%a.out
#SBATCH --error=logs/%x-%A_%a.err

set -euo pipefail
cd "${SLURM_SUBMIT_DIR}"
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK}"
export MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK}"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1

config="${1:?Pass the model configuration}"
data="${2:?Pass prepared data directory}"
out="${3:?Pass the separate output directory}"
python="${4:?Pass the Python executable}"
seed=$("$python" -c 'import json, sys; print(json.load(open(sys.argv[1]))["training"]["seeds"][int(sys.argv[2])])' \
    "$config" "$SLURM_ARRAY_TASK_ID")
exec "$python" -m periodic_meno train --config "$config" --data "$data" --out "$out" \
    --device cuda --seed "$seed" --no-plots
