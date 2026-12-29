#!/usr/bin/env python3
"""Edit SETTINGS, then run python3 run_stella.py in a ONE-core allocation.

Run build_stella.py first. This script reads its prepared setup and runs
serial hydro only; it never rebuilds the code or opacity tables.
"""
from tools import stella_workflow as workflow

# ================= EDIT RUN SETTINGS HERE =================
SETTINGS = {
    "output_dir": "output",       # Same folder used by build_stella.py
    "end_days": None,             # None uses the endpoint selected during build
    "end_time_seconds": None,     # Alternative absolute age; end_days must be None
    "max_steps": 10_000_000,
    "max_seconds": None,          # Optional hydro wall-time cap, seconds
    "small_dt": 1e-10,            # Stop after sustained tiny accepted steps
    "small_dt_steps": 100,
    "stall_seconds": 600,         # Wall seconds with no accepted step
}
# Group count, composition, and model identity are read from the completed build.


def main(settings=None):
    run = workflow.load_prepared_run(workflow.merge_settings(SETTINGS, settings))
    workflow.print_summary(run)
    workflow.update_run_controls(run)
    return workflow.run_hydrodynamics(run)


if __name__ == "__main__":
    workflow.entrypoint(main, __file__)
