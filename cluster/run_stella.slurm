#!/usr/bin/env bash
#SBATCH --job-name=stella
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=12:00:00
#SBATCH --output=stella-%j.out
#SBATCH --signal=B:TERM@120

set -euo pipefail

# Add your cluster's account/partition flags to sbatch, and load a matched
# GNU Fortran (>=10) / MPI environment here, for example:
# module load PrgEnv-gnu
# Run only after build_stella.py finishes. Serial hydro needs one task.

cd "${SLURM_SUBMIT_DIR:?Submit from the OpenStella checkout}"
# Select the desired run output_dir; build_dir=None uses the latest successful build.
STELLA_CODE_DIR="$PWD"
export OMP_NUM_THREADS=1

# Background + wait lets the batch shell forward Slurm's warning signal to
# the Python monitor, which records a stop reason and terminates its solver.
python3 -u "$STELLA_CODE_DIR/run_stella.py" &
runner_pid=$!
trap 'kill -TERM "$runner_pid" 2>/dev/null || true' TERM INT
set +e
wait "$runner_pid"
runner_status=$?
if kill -0 "$runner_pid" 2>/dev/null; then
    wait "$runner_pid"
    runner_status=$?
fi
exit "$runner_status"
