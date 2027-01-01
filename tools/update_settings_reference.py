#!/usr/bin/env python3
"""Generate the settings table from the build/run SETTINGS dictionaries."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build_stella  # noqa: E402
import run_stella  # noqa: E402
import restart_stella  # noqa: E402

NOTES = {
    "model_file": "Model .hyd/.abn/.dat or stem. Relative to the code checkout; matching inputs must be together.",
    "output_dir": "New lean run or restart folder, relative to the launch directory. Existing folders are never overwritten.",
    "source_dir": "Stopped run to continue, relative to the launch directory. Its checkpoint set, executable, and tables are reused; the source stays unchanged.",
    "restart_build_dir": "None reuses the source solver if it has the restart I/O fix. For older runs, select a completed corrected build with matching inputs, grid, and physics. Relative to launch directory.",
    "build_dir": "Build script: new directory to create; None generates a name under .stella_builds/. Run script: completed build to reuse; None selects the latest successful build. Relative paths start at the code checkout.",
    "end_days": "Absolute physical stopping age in days, not added duration. None retains the input/prepared endpoint unless end_time_seconds is set.",
    "max_steps": "Step budget. None retains the input budget; explicit values also move the debug threshold beyond the budget.",
    "frequency_groups": "Actual transport groups, integer 40..200. None keeps the source template. Fresh binaries and matching tables are built.",
    "no_decay": "True removes Ni56 and its heating in the run copy; False retains supplied Ni56. Original inputs are unchanged.",
    "opacity_skip": "Composition sampling stride. Larger values generate fewer samples and faster tables, but approximate composition more coarsely. With 411 zones, 125 generates four samples; 4 generates 103. This is a scientific accuracy choice.",
    "cc": "C compiler for Trefor.",
    "fc": "GNU Fortran compiler, version 10 or newer.",
    "mpifc": "Matching GNU MPI Fortran wrapper; ftn may be appropriate on GNU Cray environments.",
    "launcher": "auto selects srun under Slurm, mpirun otherwise. Explicit srun or mpirun are also accepted.",
    "mpi_command": "Optional command string containing {ranks} and {exe}, e.g. srun --mpi=pmix -n {ranks} {exe}. No shell evaluation.",
    "end_time_seconds": "Alternative absolute stopping age in seconds; set end_days=None when using it.",
    "max_seconds": "Optional hydro wall-time cap, seconds; None disables this script cap. Scheduler limits still apply.",
    "small_dt": "Accepted-step threshold in physical seconds for the small-step guard.",
    "small_dt_steps": "Consecutive accepted steps below small_dt before stopping.",
    "stall_seconds": "Wall seconds without a new accepted step before stopping.",
}


def render():
    keys=set(build_stella.SETTINGS) | set(run_stella.SETTINGS) | set(restart_stella.SETTINGS)
    assert set(NOTES)==keys, "Document every setting"
    def table(settings):
        return "| Setting | Current default | Meaning |\n| --- | --- | --- |\n" + "\n".join(
            f"| `{key}` | `{value!r}` | {NOTES[key]} |" for key,value in settings.items()) + "\n"
    return """# Build and run settings

[Guide contents](../USER_GUIDE.md) · [Input formats](INPUTS_AND_CONFIGURATION.md)

Edit the seven visible choices inside build_stella.py and the three inside
run_stella.py. Routine compiler and monitoring choices are inherited from
BUILD_DEFAULTS and RUN_DEFAULTS in tools/stella_workflow.py:

```bash
python3 build_stella.py
python3 run_stella.py
```

Wait for the first command to finish successfully before the second. Build
needs six cores for opacity generation; hydro needs one. Neither script takes
command-line arguments or asks interactive menu questions.

## Build settings

""" + table({k:v for k,v in build_stella.SETTINGS.items() if k not in build_stella.workflow.BUILD_DEFAULTS}) + """

Build end_days is the planned physical stopping age and determines opacity
coverage; it is written into the prepared .dat. Build defaults to 300 days.
Build build_dir selects a new named build directory, including outside the
checkout. None generates a directory under .stella_builds/. Existing directories
are never overwritten. The runtime output_dir is separate. New builds preserve
older builds; latest.json changes only after the new build succeeds, including
when building outside the checkout.

## Run settings

""" + table({k:v for k,v in run_stella.SETTINGS.items() if k not in run_stella.workflow.RUN_DEFAULTS}) + """

## Restart settings

""" + table({k:v for k,v in restart_stella.SETTINGS.items() if k not in restart_stella.workflow.RUN_DEFAULTS}) + """

Run python3 restart_stella.py in a one-core allocation after editing these
settings. It uses a fresh output directory and the stopped run's own binary
and tables. This is a legacy cold continuation, not an exact solver-state
restore. See [restart requirements and validation](TROUBLESHOOTING_AND_VALIDATION.md#5-restarts-and-scheduler-stops).

## Automatic defaults (advanced)

These keep the same behavior as before the settings simplification. To change
one, add its key to the relevant entry script's SETTINGS dictionary after the
`**workflow...DEFAULTS` line. Values recorded in build_settings.json and
run_settings.json include these defaults.

### Build defaults

""" + table(build_stella.workflow.BUILD_DEFAULTS) + """

### Run defaults

""" + table(run_stella.workflow.RUN_DEFAULTS) + """

Run end_days=None retains the prepared endpoint. An explicit runtime endpoint
must remain inside the built opacity coverage. Runtime max_steps selects the
step budget without recompilation. The runner has no model, frequency, decay,
compiler, or opacity-generator settings; it reads these from the completed
build and never performs those tasks.

Model input paths resolve from the code checkout. The run script selects the
latest completed build by default, or a specific build_dir. It copies only
runtime files into its new output_dir: executable, initial model/Ni profile,
opacity tables, controls, grid metadata, and provenance. Sources, objects,
compiler modules, Eve/opacity executables, and build logs remain in the cache.

Run output_dir resolves from the launch/submission directory. For example,
launching from run_z37/ with output_dir="output" uses run_z37/output/.
The run folder must be new. A successful build is reusable for multiple fresh
run folders; copied controls are independent of the saved build.

Recorded runs can be continued with restart_stella.py within its documented
constraints; run_stella.py remains for fresh runs. Build and run settings
are saved as build_settings.json and run_settings.json. Shared validation is in
tools/stella_workflow.py; low-level build/monitor code is in
 tools/run_stella_local.py. The short entry scripts show the task order and
selected make targets. Full commands and flags are printed and logged.

There is no gray option; frequency convergence remains a scientific check.
Regenerate with `python3 tools/update_settings_reference.py`; verify with
`python3 tools/update_settings_reference.py --check`.
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "docs/reference/SETTINGS.md"
    expected = render()
    if args.check:
        if not path.exists() or path.read_text() != expected:
            parser.exit(1, "Settings reference is out of date; regenerate it.\n")
        print("Settings reference matches build, run, and restart scripts.")
    else:
        path.write_text(expected)
        print(path)


if __name__ == "__main__":
    main()
