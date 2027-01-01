#!/usr/bin/env python3
"""Edit SETTINGS and run python3 restart_stella.py in a ONE-core allocation.

Continue a stopped GNU serial run in a NEW output directory. The original run
is preserved. This legacy cold restart is not a bit-for-bit continuation;
validate its scientific accuracy before using it for production results.
"""
from tools import stella_workflow as workflow
from tools.stella_restart import prepare_restart

SETTINGS = {
    **workflow.RUN_DEFAULTS,
    "source_dir": "output",
    "output_dir": "output_restart",
    "restart_build_dir": None,  # For older runs: matching build with the restart I/O fix.
    "end_days": None,  # None retains the source run's endpoint; otherwise absolute age.
}


def main(settings=None):
    run = prepare_restart(workflow.merge_settings(SETTINGS, settings))
    return workflow.run_hydrodynamics(run)


if __name__ == "__main__":
    workflow.entrypoint(main, __file__)
