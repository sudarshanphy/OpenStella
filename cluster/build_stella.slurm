#!/usr/bin/env bash
#SBATCH --job-name=stella_build
#SBATCH --nodes=1
#SBATCH --ntasks=6
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=12:00:00
#SBATCH --output=stella-build-%j.out

set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?Submit from the OpenStella checkout}"
# Load your site's matched GNU/MPI environment here.
# For a GNU Cray environment: module load PrgEnv-gnu
# Set build_stella.py SETTINGS["mpifc"] = "ftn" if that is the MPI wrapper.
STELLA_CODE_DIR="$PWD"
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
exec python3 -u "$STELLA_CODE_DIR/build_stella.py"
