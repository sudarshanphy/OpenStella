# Command-line reference

[Guide contents](../USER_GUIDE.md) · [Input reference](INPUTS_AND_CONFIGURATION.md)

This option table and help text are generated from the current top-level
runner. Regenerate with `python3 tools/update_cli_reference.py`; check for
drift with `python3 tools/update_cli_reference.py --check`.

## Options

| Argument | Default | Meaning |
| --- | --- | --- |
| `-h, --help` | `—` | show this help message and exit |
| `filename` | `required` | model .hyd, .abn, .dat, or filename stem |
| `--work-dir` | `unset` | fresh output/build directory; default: stella_runs/&lt;model&gt;_&lt;timestamp&gt; |
| `--no-decay` | `False` | set Ni56 to zero, transferring its fraction to Fe; no radioactive heating |
| `--launcher` | `auto` | MPI launcher for opacity generation; auto selects srun inside Slurm, mpirun otherwise. Choices: auto, srun, mpirun. |
| `--mpi-command` | `unset` | custom command with {ranks} and {exe}, e.g. 'srun --mpi=pmix -n {ranks} {exe}' |
| `--cc` | `gcc` | C compiler used to build Trefor. |
| `--fc` | `gfortran` | GNU Fortran 10 or newer |
| `--mpifc` | `mpif90` | matching GNU MPI wrapper; e.g. ftn on a GNU Cray environment |
| `--opacity-skip` | `4` | sample composition every N zones (default: 4) |
| `--end-time-seconds` | `unset` | absolute physical stopping time; default: TcurB from .dat |
| `--days` | `unset` | absolute physical stopping age in days, e.g. --days 300 |
| `--max-steps` | `unset` | override NSTMAX in the copied .dat |
| `--max-seconds` | `unset` | optional wall-time cap for hydrodynamics; default: no script cap |
| `--small-dt` | `1e-10` | physical seconds, not internal STELLA units |
| `--small-dt-steps` | `100` | Consecutive accepted timesteps below --small-dt before the monitor stops. |
| `--stall-seconds` | `600` | Wall seconds without a newly accepted step before the monitor stops. |
| `--stage` | `all` | all runs the complete pipeline; prepare builds and initializes; opacity generates tables; run evolves a prepared model. Choices: all, prepare, opacity, run. |

`--days` and `--end-time-seconds` are mutually exclusive and specify absolute
physical age. Without either, the copied input's `TcurB` is used. Endpoint
must exceed snapshot age for preparation. Numeric overrides must be positive
and finite. `--opacity-skip` must not exceed the zone count.

The model stem must contain at most 40 letters, digits, underscores, or hyphens.
The work path must have no whitespace. Preparation requires a fresh directory;
later stages require `--work-dir`. Tables and metadata from preparation remain
authoritative. Changing composition/radioactivity or extending beyond prepared
opacity coverage requires a fresh setup.

The MPI command runs six opacity workers, with placeholders substituted as
individual command arguments. It is not evaluated by a shell. Hydrodynamics
uses a single process. See the [cluster guide](../../CLUSTER_RUN_GUIDE.md)
for allocation and compiler-module examples.

There is currently no `--gray`, `--frequency-groups`, or automatic restart
option. Frequency dimensions are compile-time controls; see the
[physics chapter](PHYSICS_AND_NUMERICS.md). The older local helper has a
different CLI and diagnostic defaults; the table here describes
`run_stella.py` only.

## Exact help text

```text
usage: run_stella.py [-h] [--work-dir WORK_DIR] [--no-decay]
                     [--launcher {auto,srun,mpirun}]
                     [--mpi-command MPI_COMMAND] [--cc CC] [--fc FC]
                     [--mpifc MPIFC] [--opacity-skip OPACITY_SKIP]
                     [--end-time-seconds END_TIME_SECONDS | --days DAYS]
                     [--max-steps MAX_STEPS] [--max-seconds MAX_SECONDS]
                     [--small-dt SMALL_DT] [--small-dt-steps SMALL_DT_STEPS]
                     [--stall-seconds STALL_SECONDS]
                     [--stage {all,prepare,opacity,run}]
                     filename

Run a FLASH-X-derived STELLA input pair locally or inside a cluster
allocation. Example: python3 run_stella.py
z37_model/generate_input/z37_2575_0490_comb02.hyd --no-decay The matching .abn
and .dat files must be next to the supplied filename.

positional arguments:
  filename              model .hyd, .abn, .dat, or filename stem

options:
  -h, --help            show this help message and exit
  --work-dir WORK_DIR   fresh output/build directory; default:
                        stella_runs/<model>_<timestamp>
  --no-decay            set Ni56 to zero, transferring its fraction to Fe; no
                        radioactive heating
  --launcher {auto,srun,mpirun}
  --mpi-command MPI_COMMAND
                        custom command with {ranks} and {exe}, e.g. 'srun
                        --mpi=pmix -n {ranks} {exe}'
  --cc CC
  --fc FC               GNU Fortran 10 or newer
  --mpifc MPIFC         matching GNU MPI wrapper; e.g. ftn on a GNU Cray
                        environment
  --opacity-skip OPACITY_SKIP
                        sample composition every N zones (default: 4)
  --end-time-seconds END_TIME_SECONDS
                        absolute physical stopping time; default: TcurB from
                        .dat
  --days DAYS           absolute physical stopping age in days, e.g. --days
                        300
  --max-steps MAX_STEPS
                        override NSTMAX in the copied .dat
  --max-seconds MAX_SECONDS
                        optional wall-time cap for hydrodynamics; default: no
                        script cap
  --small-dt SMALL_DT   physical seconds, not internal STELLA units
  --small-dt-steps SMALL_DT_STEPS
  --stall-seconds STALL_SECONDS
  --stage {all,prepare,opacity,run}
```
