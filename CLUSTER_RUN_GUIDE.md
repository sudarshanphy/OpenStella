# Running a FLASH-X model with STELLA on a cluster

For physics, directory organization, file formats, all command-line options,
and output interpretation, see the [full user guide](docs/USER_GUIDE.md).

## Filename-in, fresh-run-out

The entry point needs a model filename, with matching `.hyd`, `.abn`, and
`.dat` files in the same directory:

```bash
python3 run_stella.py z37_model/generate_input/z37_2575_0490_comb02.hyd --no-decay --days 300 --max-steps 1000000
```

Run this **inside a compute allocation**, with Python 3.8+, GNU Fortran 10+,
GCC, Make, and a matching MPI environment loaded. Python uses only the
standard library; NumPy, h5py, and yt are needed for the separate FLASH-X
conversion scripts, not for running already converted STELLA inputs.

This command builds Trefor, Eve, the opacity generator, and STELLA on the
cluster. It prepares the model, makes fresh opacity tables with six MPI
workers, and evolves the model. It chooses `srun` inside Slurm and `mpirun`
otherwise. STELLA's hydrodynamic solver itself is serial in this build.

`--days 300` means **absolute model age 300 days**, retaining the FLASH-X
initial age. It does not mean 300 additional days after the snapshot. The
`.dat` stopping time and step limit are changed only in the run copy.
Prescribed output times are extended to cover the new endpoint, keeping the
existing early outputs and adding approximately five-day late outputs where
the 80-slot format permits. `--max-steps` is a ceiling, not a guarantee of
reaching the requested age. Unlike the earlier diagnostic helper, this
cluster entry point has **no default 30-minute wall-time cap**.
When `--max-steps` raises the budget, the runner also moves `NDebug` beyond
that budget so the old debug threshold does not trigger large Jacobian dumps.

Each invocation creates `stella_runs/<model>_<timestamp>/`. Pass
`--work-dir /path/on/scratch/my_run` to choose a fresh directory. Concurrent
models must have different work directories. Work directories are ignored by
Git. Outputs and binaries do not need to be pushed to the cluster.

Commit the Python entry point **and** its `tools/run_stella_local.py` dependency,
the Slurm template, and the three Fortran changes (`eve/evesn2.trf`,
`src/volenpumnoint.trf`, `strad/gdepos6.trf`). Pushing only the top-level
Python file will omit the physics fixes and shared runner. Include this guide
and the regression tests. The existing `snec_workflow/` work is unrelated to
these changes.

## Slurm submission

From the checkout's root on the cluster:

```bash
# Load your site's matched GNU/MPI environment first.
sbatch --account=YOUR_ACCOUNT --partition=YOUR_PARTITION \
  cluster/run_stella.slurm \
  z37_model/generate_input/z37_2575_0490_comb02.hyd \
  --no-decay --days 300 --max-steps 1000000
```

Replace the account and partition, and adjust the script's 12-hour wall time
and 16 GB memory request to your queue and model. The template requests one
node and six MPI tasks for opacity preparation. It runs one hydrodynamic
process afterward. It does not submit other jobs, send emails, or use GPUs.

On a Cray system using the GNU programming environment, the MPI compiler
wrapper may be `ftn`:

```bash
module load PrgEnv-gnu
sbatch --account=YOUR_ACCOUNT cluster/run_stella.slurm \
  z37_model/generate_input/z37_2575_0490_comb02.hyd \
  --mpifc ftn --no-decay --days 300 --max-steps 1000000
```

Compiler/module names and Slurm's MPI plugin are site specific. Options:

```bash
--fc gfortran --mpifc mpif90
--mpi-command 'srun --mpi=pmix -n {ranks} {exe}'
```

The selected `mpif90`/`ftn` must use a GNU compiler compatible with `--fc`.
The supplied MPI front end assigns one opacity epoch per rank: **six ranks
are required**. Do not launch six copies of the serial STELLA solver.
Outside Slurm, `--launcher mpirun` uses a generic MPI command. A small Open MPI
workstation may need an explicit local-only override:
`--mpi-command 'mpirun --oversubscribe -n {ranks} {exe}'`.

To put jobs on scratch, set `STELLA_RUN_ROOT` before `sbatch`:

```bash
export STELLA_RUN_ROOT=/your/scratch/path/stella_runs
```

## Ni56 and decay heating

The artificial `1e-6` Ni56 fraction floor in `eve/evesn2.trf` has been removed.
The default now preserves the supplied fraction, including zero. A lower
artificial Ni floor is not required by the implemented zero-Ni path.
Eve's existing normalization of rounded abundance sums is retained.

For a recombination-focused, non-radioactive model, use **`--no-decay`**:

- The copied `.abn` file's radioactive Ni56 column is set to zero.
- Its tiny removed fraction is transferred to the Fe proxy, keeping the
  abundance sum and Eve's initial Fe-group EOS proxy. Stable Ni58 is unchanged.
- The copied `.dat` file's uniform radioactive source is zeroed.
- With zero Ni mass, `Gdepos` clears deposition and returns without gamma-ray
  transport. `VOLEN` omits decay heating but retains any explicitly configured
  thermal bomb. The supplied z37 bomb energies are zero.
- Ordinary thermal energy, hydrodynamics, EOS ionization/recombination, and
  optical radiation transport remain active.

For a genuinely Ni-rich model, this flag intentionally changes the physical
model; omit it when radioactive heating should be included. The current
converter does not carry an independently specified initial Co56 distribution;
its network reduction and Ni/Co/Fe history need review for Ni-rich snapshots.

The solver's velocity, temperature, and radiation accuracy floors are
different from the Ni abundance floor. The runner preserves those settings
and `EPS`; it does not relax accuracy to speed up a run.

## Opacity ages and composition grid

Opacity-table time really matters. The supplied `ronfitab.trf` originally
used six logarithmically spaced epochs from day 1 to day 100. It computes
`dt = table_age - initial_model_age` and stops for negative dt. Simply
resetting an evolved FLASH-X model's age to zero is not a consistent fix.

For each fresh run, the runner derives six epochs with:

- first age = max(day 1, FLASH age plus a tiny rounding margin);
- final age = max(day 100, requested stopping age, 1.01 times first age).

Both opacity-generation source files in the isolated run copy are updated.
STELLA reads the resulting epochs from the tables. A 300-day run therefore
gets tables extending to at least day 300, and a five-day FLASH snapshot does
not attempt to make a one-day table. Six epochs over a wider range are still
an approximation; assess epoch-grid sensitivity for quantitative results.

The default composition stride is **four zones**, using the stratified
`opacitySample.inc`, instead of the earlier homogeneous-test setup. Finer
strides cost more CPU and memory. Check grid convergence for the H/He
recombination front. `--opacity-skip 2` or `1` is available for convergence
tests. Every change of composition, spatial grid, frequency grid, or opacity
epochs needs a consistent rebuild and fresh tables; the runner does both.

## Monitoring and stopping

Inside the chosen work directory:

- `setup.json`: input hashes, source commit, no-decay setting, grid and epochs.
- `logs/`: build, Eve, opacity, and solver logs.
- `run/strad/progress.tsv`: accepted step, physical age in seconds, accepted
  dt in seconds, next proposed dt in seconds.
- `run_status.json`: final stop reason and whether the requested age was reached.
- `res/`: products moved here after a normal solver exit, including `.lbol`,
  `.ph`, `.tt`, `.swd`, and `.res` when produced by this version.
- `run/strad/`: active files and checkpoints; stopped runs can leave products here.

The defaults stop after 100 consecutive accepted steps below `1e-10` physical
seconds, or 600 wall seconds without an accepted step. Tune with `--small-dt`,
`--small-dt-steps`, and `--stall-seconds`. An optional `--max-seconds` caps
hydrodynamic wall time. Slurm termination is handled during hydrodynamics so
the monitor records the signal and terminates its solver process. This does
not force a new checkpoint; existing periodic checkpoints are retained.

Exit code 0 means the requested physical age was reached. Code 2 means an
early stop, including the step limit or watchdog. Legacy Fortran can exit
with code zero after an internal `STOP`, so the wrapper checks telemetry and
the requested endpoint as well. Always inspect `run_status.json` and the log.

For diagnostics, `--stage prepare`, `--stage opacity`, and `--stage run`
separate the phases. Later phases need the same model filename and explicit
`--work-dir`. Build-time physics settings come from the prepared directory.
The helper deliberately refuses to overwrite completed run status; restarting
from a checkpoint is not automatic in this script.

## Before interpreting a 100–300 day light curve

The z37 converter retains all cells outside its first velocity-cut cell,
including inward-moving and bound material. That can represent substantial
fallback; a fixed inner Lagrangian boundary is not a model of accretion onto
the central object. Do not silently remove these shells or clamp their
velocities to make timesteps larger.

The conversion currently averages temperature and cell velocities. It needs
an EOS/energy-conservation and face-velocity check for quantitative handoffs,
especially across a shock. Verify mass, momentum, total energy (including
radiation), EOS energy conventions, and the central mass/radius. Turning off
radioactivity isolates one heating source; it does not prove that recombination
dominates all other luminosity sources in a weak, possibly bound outflow.

Prefer a handoff while the forward shock is optically trapped, before
significant radiative escape if FLASH-X did not include that escape. The
physical breakout criterion is roughly optical depth ahead of the shock
equal to `c / v_shock`; there is no universal number of seconds before it.
Here `v_shock` is the shock propagation speed measured across snapshots, not
simply the maximum fluid velocity. Include overlying CSM in the optical depth.
Compare multiple handoff snapshots and spatial/opacity resolutions, and
check whether the later recombination and luminosity histories converge.
[Radiation-mediated breakout criterion](https://arxiv.org/abs/1103.5075),
[MESA/STELLA coupling](https://arxiv.org/abs/1710.08424).

Track the temperature and ionization profiles, photospheric mass/radius, and
energy budget alongside luminosity. This source uses an LTE/Saha EOS with
ionization energy; it is not a validation of non-LTE or fully nebular spectra
at late times. A short successful numerical test does not validate a
300-day recombination light curve.

## Validation performed locally

The GNU build and full prepare/opacity/hydrodynamics pipeline were smoke-tested
on the 415-zone z37 model with zero Ni and a deliberately short endpoint.
That run completed in five accepted steps; all 415 initialized Ni fractions
were exactly zero. The coarse opacity stride used to keep this smoke test
short is not the production default. Trace Ni input was also checked against
Eve's existing abundance normalization, with no artificial floor.

`tests/verify_radioactivity.trf` exercises the actual Fortran routines: zero
gamma deposition, zero decay heating, retention of thermal-bomb heating, and
retention of heating from nonzero trace Ni. Fast wrapper regressions run with:

```bash
python3 -m unittest discover -s tests -v
bash -n cluster/run_stella.slurm
```

The Slurm template has been syntax-checked, not submitted to your cluster.
No 300-day light curve has been validated by these short tests.
