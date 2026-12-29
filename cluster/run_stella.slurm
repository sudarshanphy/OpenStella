#!/usr/bin/env bash
#SBATCH --job-name=stella
#SBATCH --nodes=1
#SBATCH --ntasks=6
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=12:00:00
#SBATCH --output=stella-%j.out
#SBATCH --signal=B:TERM@120

set -euo pipefail

# Add your cluster's account/partition flags to sbatch, and load a matched
# GNU Fortran (>=10) / MPI environment here, for example:
# module load PrgEnv-gnu
# On a Cray environment, pass --mpifc ftn after the model filename.

if [ "$#" -lt 1 ]; then
    echo "Usage: sbatch [site options] cluster/run_stella.slurm MODEL.hyd [runner options]"
    exit 1
fi

cd "${SLURM_SUBMIT_DIR:?Submit from the OpenStella checkout}"
model_file=$1
shift
run_root=${STELLA_RUN_ROOT:-"$PWD/stella_runs"}
run_directory="$run_root/stella_${SLURM_JOB_ID}"
export OMP_NUM_THREADS=1

# Background + wait lets the batch shell forward Slurm's warning signal to
# the Python monitor, which records a stop reason and terminates its solver.
python3 -u run_stella.py "$model_file" --work-dir "$run_directory" "$@" &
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
