#!/usr/bin/env python3
"""Edit SETTINGS, then run python3 build_stella.py in a SIX-core allocation.

This prepares the model, compiles the programs, runs Eve, and generates
opacity tables. It does not start hydrodynamic evolution.
"""
from tools import stella_workflow as workflow

# ================= EDIT BUILD SETTINGS HERE =================
SETTINGS = {
    "model_file": "z37_model/generate_input/z37_2575_0490_comb02.hyd",
    "output_dir": "output",       # New folder, relative to launch directory
    "frequency_groups": 100,      # 40..200; fixed for this build
    "no_decay": True,             # False retains supplied Ni56 heating
    "opacity_skip": 4,            # Composition sampling stride
    "end_days": 300.0,            # Planned stop; tables cover at least this age
    "end_time_seconds": None,     # Alternative: set end_days=None
    "cc": "gcc",
    "fc": "gfortran",
    "mpifc": "mpif90",            # Matched GNU MPI wrapper
    "launcher": "auto",           # srun under Slurm; mpirun otherwise
    "mpi_command": None,          # Optional string with {ranks} and {exe}
}
# Model paths start at the code checkout; output paths start at launch cwd.


def main(settings=None):
    build = workflow.configure_build(workflow.merge_settings(SETTINGS, settings))
    workflow.print_summary(build, building=True)
    workflow.prepare_files(build)
    # GNU legacy flags + Trefor are selected by the shared build implementation.
    # eve2 reads imported profiles; stella6y12m uses the tested serial Y12M solver.
    # inner selects mixed-composition opacity with inner-shell photoionization.
    workflow.compile_programs(build, stella_target="stella6y12m", opacity_target="inner")
    workflow.initialize_model(build)
    workflow.generate_opacity_tables(build)
    workflow.finish_build(build)
    return 0


if __name__ == "__main__":
    workflow.entrypoint(main, __file__)
