#!/usr/bin/env python3
"""Edit SETTINGS, then run python3 build_stella.py in a SIX-core allocation.

This prepares the model, compiles the programs, runs Eve, and generates
opacity tables. It does not start hydrodynamic evolution.
"""
from tools import stella_workflow as workflow

# ================= EDIT BUILD SETTINGS HERE =================
SETTINGS = {
    **workflow.BUILD_DEFAULTS,     # Compiler defaults; normally leave these alone
    "build_dir": None,            # Or a new named directory, e.g. /projectU/sneopane/OpenStellaBuilds/z37_2575_40g
    "model_file": "z37_model/generate_input/z37_2575_0490_comb02_v100.hyd",
    "frequency_groups": 40,      # 40..200; fixed for this build
    "no_decay": True,             # False retains supplied Ni56 heating
    "opacity_skip": 125,          # Larger = fewer composition samples, faster tables
    "end_days": 300.0,            # Planned stop; tables cover at least this age
    "mpi_command": "mpirun --oversubscribe -n {ranks} {exe}",  # Local laptop; None for auto on cluster
}
# build_dir=None stores builds automatically under .stella_builds/.
# The run script alone selects an output directory.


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
