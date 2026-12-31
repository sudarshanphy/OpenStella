#!/usr/bin/env python3
"""Edit SETTINGS, then run python3 run_stella.py in a ONE-core allocation.

Run build_stella.py first. This script reads its prepared setup and runs
serial hydro only; it never rebuilds the code or opacity tables.
"""
from tools import stella_workflow as workflow

# ================= EDIT RUN SETTINGS HERE =================
SETTINGS = {
    **workflow.RUN_DEFAULTS,      # Step budget and monitoring; normally leave alone
    "output_dir": "output",       # New run folder, relative to launch directory
    "build_dir": None,            # None selects the latest successful build
    "end_days": 20,              # Absolute age in days; None uses build endpoint
}
# Group count, composition, and model identity are read from the completed build.


def main(settings=None):
    run = workflow.load_prepared_run(workflow.merge_settings(SETTINGS, settings))
    workflow.print_summary(run)
    workflow.stage_run_files(run)
    workflow.update_run_controls(run)
    return workflow.run_hydrodynamics(run)


if __name__ == "__main__":
    workflow.entrypoint(main, __file__)
