# Build and run settings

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

| Setting | Current default | Meaning |
| --- | --- | --- |
| `build_dir` | `None` | Build script: new directory to create; None generates a name under .stella_builds/. Run script: completed build to reuse; None selects the latest successful build. Relative paths start at the code checkout. |
| `model_file` | `'z37_model/generate_input/z37_2575_0490_comb02_v100.hyd'` | Model .hyd/.abn/.dat or stem. Relative to the code checkout; matching inputs must be together. |
| `frequency_groups` | `40` | Actual transport groups, integer 40..200. None keeps the source template. Fresh binaries and matching tables are built. |
| `no_decay` | `True` | True removes Ni56 and its heating in the run copy; False retains supplied Ni56. Original inputs are unchanged. |
| `opacity_skip` | `125` | Composition sampling stride. Larger values generate fewer samples and faster tables, but approximate composition more coarsely. With 411 zones, 125 generates four samples; 4 generates 103. This is a scientific accuracy choice. |
| `end_days` | `300.0` | Absolute physical stopping age in days, not added duration. None retains the input/prepared endpoint unless end_time_seconds is set. |
| `mpi_command` | `'mpirun --oversubscribe -n {ranks} {exe}'` | Optional command string containing {ranks} and {exe}, e.g. srun --mpi=pmix -n {ranks} {exe}. No shell evaluation. |


Build end_days is the planned physical stopping age and determines opacity
coverage; it is written into the prepared .dat. Build defaults to 300 days.
Build build_dir selects a new named build directory, including outside the
checkout. None generates a directory under .stella_builds/. Existing directories
are never overwritten. The runtime output_dir is separate. New builds preserve
older builds; latest.json changes only after the new build succeeds, including
when building outside the checkout.

## Run settings

| Setting | Current default | Meaning |
| --- | --- | --- |
| `output_dir` | `'output'` | New lean run or restart folder, relative to the launch directory. Existing folders are never overwritten. |
| `build_dir` | `None` | Build script: new directory to create; None generates a name under .stella_builds/. Run script: completed build to reuse; None selects the latest successful build. Relative paths start at the code checkout. |
| `end_days` | `20` | Absolute physical stopping age in days, not added duration. None retains the input/prepared endpoint unless end_time_seconds is set. |


## Restart settings

| Setting | Current default | Meaning |
| --- | --- | --- |
| `source_dir` | `'output'` | Stopped run to continue, relative to the launch directory. Its checkpoint set, executable, and tables are reused; the source stays unchanged. |
| `output_dir` | `'output_restart'` | New lean run or restart folder, relative to the launch directory. Existing folders are never overwritten. |
| `restart_build_dir` | `None` | None reuses the source solver if it has the restart I/O fix. For older runs, select a completed corrected build with matching inputs, grid, and physics. Relative to launch directory. |
| `end_days` | `None` | Absolute physical stopping age in days, not added duration. None retains the input/prepared endpoint unless end_time_seconds is set. |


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

| Setting | Current default | Meaning |
| --- | --- | --- |
| `end_time_seconds` | `None` | Alternative absolute stopping age in seconds; set end_days=None when using it. |
| `cc` | `'gcc'` | C compiler for Trefor. |
| `fc` | `'gfortran'` | GNU Fortran compiler, version 10 or newer. |
| `mpifc` | `'mpif90'` | Matching GNU MPI Fortran wrapper; ftn may be appropriate on GNU Cray environments. |
| `launcher` | `'auto'` | auto selects srun under Slurm, mpirun otherwise. Explicit srun or mpirun are also accepted. |


### Run defaults

| Setting | Current default | Meaning |
| --- | --- | --- |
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
