# Build and run settings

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

| Setting | Current default | Meaning |
| --- | --- | --- |
| `model_file` | `'z37_model/generate_input/z37_2575_0490_comb02.hyd'` | Model .hyd/.abn/.dat or stem. Relative to the code checkout; matching inputs must be together. |
| `output_dir` | `'output'` | Build requires a new folder; run selects that prepared folder. Relative to the launch directory. |
| `frequency_groups` | `100` | Actual transport groups, integer 40..200. None keeps the source template. Fresh binaries and matching tables are built. |
| `no_decay` | `True` | True removes Ni56 and its heating in the run copy; False retains supplied Ni56. Original inputs are unchanged. |
| `opacity_skip` | `4` | Positive integer composition sampling stride. 1 samples every zone; 4 is the usual faster default. |
| `end_days` | `300.0` | Absolute physical stopping age in days, not added duration. None retains the input/prepared endpoint unless end_time_seconds is set. |
| `end_time_seconds` | `None` | Alternative absolute stopping age in seconds; set end_days=None when using it. |
| `cc` | `'gcc'` | C compiler for Trefor. |
| `fc` | `'gfortran'` | GNU Fortran compiler, version 10 or newer. |
| `mpifc` | `'mpif90'` | Matching GNU MPI Fortran wrapper; ftn may be appropriate on GNU Cray environments. |
| `launcher` | `'auto'` | auto selects srun under Slurm, mpirun otherwise. Explicit srun or mpirun are also accepted. |
| `mpi_command` | `None` | Optional command string containing {ranks} and {exe}, e.g. srun --mpi=pmix -n {ranks} {exe}. No shell evaluation. |


Build end_days is the planned physical stopping age and determines opacity
coverage; it is written into the prepared .dat. Build defaults to 300 days.
Build-time changes require a fresh output_dir and new matching binaries/tables.

## Run settings

| Setting | Current default | Meaning |
| --- | --- | --- |
| `output_dir` | `'output'` | Build requires a new folder; run selects that prepared folder. Relative to the launch directory. |
| `end_days` | `None` | Absolute physical stopping age in days, not added duration. None retains the input/prepared endpoint unless end_time_seconds is set. |
| `end_time_seconds` | `None` | Alternative absolute stopping age in seconds; set end_days=None when using it. |
| `max_steps` | `10000000` | Step budget. None retains the input budget; explicit values also move the debug threshold beyond the budget. |
| `max_seconds` | `None` | Optional hydro wall-time cap, seconds; None disables this script cap. Scheduler limits still apply. |
| `small_dt` | `1e-10` | Accepted-step threshold in physical seconds for the small-step guard. |
| `small_dt_steps` | `100` | Consecutive accepted steps below small_dt before stopping. |
| `stall_seconds` | `600` | Wall seconds without a new accepted step before stopping. |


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
