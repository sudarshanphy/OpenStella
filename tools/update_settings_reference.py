#!/usr/bin/env python3
"""Generate the settings table from the build/run SETTINGS dictionaries."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build_stella  # noqa: E402
import run_stella  # noqa: E402

NOTES = {
    "model_file": "Model .hyd/.abn/.dat or stem. Relative to the code checkout; matching inputs must be together.",
    "output_dir": "Build requires a new folder; run selects that prepared folder. Relative to the launch directory.",
    "end_days": "Absolute physical stopping age in days, not added duration. None retains the input/prepared endpoint unless end_time_seconds is set.",
    "max_steps": "Step budget. None retains the input budget; explicit values also move the debug threshold beyond the budget.",
    "frequency_groups": "Actual transport groups, integer 40..200. None keeps the source template. Fresh binaries and matching tables are built.",
    "no_decay": "True removes Ni56 and its heating in the run copy; False retains supplied Ni56. Original inputs are unchanged.",
    "opacity_skip": "Positive integer composition sampling stride. 1 samples every zone; 4 is the usual faster default.",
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
    keys=set(build_stella.SETTINGS) | set(run_stella.SETTINGS)
    assert set(NOTES)==keys, "Document every setting"
    def table(settings):
        return "| Setting | Current default | Meaning |\n| --- | --- | --- |\n" + "\n".join(
            f"| `{key}` | `{value!r}` | {NOTES[key]} |" for key,value in settings.items()) + "\n"
    return """# Build and run settings

[Guide contents](../USER_GUIDE.md) · [Input formats](INPUTS_AND_CONFIGURATION.md)

Edit SETTINGS inside build_stella.py for model/grid/composition choices, and
inside run_stella.py for runtime controls. Launch from the same directory:

```bash
python3 build_stella.py
python3 run_stella.py
```

Wait for the first command to finish successfully before the second. Build
needs six cores for opacity generation; hydro needs one. Neither script takes
command-line arguments or asks interactive menu questions.

## Build settings

""" + table(build_stella.SETTINGS) + """

Build end_days is the planned physical stopping age and determines opacity
coverage; it is written into the prepared .dat. Build defaults to 300 days.
Build-time changes require a fresh output_dir and new matching binaries/tables.

## Run settings

""" + table(run_stella.SETTINGS) + """

Run end_days=None retains the prepared endpoint. An explicit runtime endpoint
must remain inside the built opacity coverage. Runtime max_steps selects the
step budget without recompilation. The runner has no model, frequency, decay,
compiler, or opacity-generator settings; it reads these from the completed
build and never performs those tasks.

Model input paths resolve from the code checkout. Both output_dir values
resolve from the launch/submission directory and must identify the same folder.
For example, launching from run_z37/ with output_dir="output" uses
run_z37/output/. The build requires a new folder and writes build_complete.json
only after preparation, compilation, Eve, and table generation succeed. The
runner requires that marker and checks the prepared model/grid/files.

A recorded hydro run cannot be automatically restarted. Build and run settings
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
        print("Settings reference matches both scripts.")
    else:
        path.write_text(expected)
        print(path)


if __name__ == "__main__":
    main()
