# Build and run STELLA on a cluster

Two short scripts use editable SETTINGS dictionaries and take no arguments:

```bash
python3 build_stella.py
python3 run_stella.py
```

Wait for a successful build before starting the run. The build prepares files,
compiles, runs Eve, and generates opacity tables with six MPI workers. The run
script loads that completed setup and starts serial hydro only.

## 1. Decide build-time physics

Edit SETTINGS near the top of build_stella.py. Its defaults select the
332.246474-second z37 model, 100 frequency
groups, no radioactive decay, composition stride four, and planned age 300 days.

Set frequency_groups=40 for a cheaper-grid comparison before building. Select
another profile with model_file, keeping matching .hyd/.abn/.dat together.
Changing frequency groups, mesh, composition, radioactive treatment, or table
coverage requires a fresh build. Inputs remain unchanged.

The build's end_days is absolute physical age and determines table coverage;
it is also written into the prepared .dat as the planned endpoint. The FLASH
initial age is retained. no_decay=True removes Ni56 in the run copy; False
retains supplied Ni56 heating. The artificial Ni floor is removed in both.

## 2. Decide runtime controls

Edit SETTINGS in run_stella.py. Choose a new output_dir; the builder has no
output-directory setting. build_dir=None automatically selects the latest
successful build, or set it to a particular saved build path.
end_days=None uses the prepared endpoint (300 days with default build settings).
An explicit different end_days is allowed inside the built opacity coverage.
max_steps defaults to 10_000_000; monitor thresholds and an optional hydro
wall-time cap are runtime controls too.

The runner does not contain frequency, model, composition, compiler, or MPI
launcher choices. It reads them from setup.json and build_complete.json.
It does not need the original ASCII inputs or compiler executables to run a
completed build, but compatible runtime libraries must still be available.
A stopped hydro run can be continued with `restart_stella.py` into a new output
directory. This is a legacy cold restart; see the
[restart requirements](docs/reference/TROUBLESHOOTING_AND_VALIDATION.md#5-restarts-and-scheduler-stops).

Set build_dir in build_stella.py to a new named directory, for example
/projectU/sneopane/OpenStellaBuilds/z37_2575_40g. None generates a name under
.stella_builds/ in the checkout. Each successful build is preserved, and latest.json points to the
most recently completed one. Failed builds leave that selection unchanged.
This cache is ignored by Git.

Only the runner creates your output_dir, relative to its launch directory.
It copies the executable, prepared initial model/Ni file, opacity tables,
controls, and metadata. All source trees, objects, build executables, and
build logs stay in the cache. Fresh runs can reuse the same saved build.
Launching from run_z37/ with output_dir="output" uses run_z37/output/.
The [settings reference](docs/reference/SETTINGS.md) lists every setting.

## 3. Spock: PBS submission

The job templates use these module names supplied from Spock's inventory:

```bash
module purge
module load openmpi/4.1.5-ucx_mt-gnu-11.4.0 python3/3.12.2
```

The build needs Python 3.8+, GCC/Make, GNU Fortran 10+, and matching GNU MPI.
Already converted inputs do not need yt/HDF5 at runtime. FLASH conversion is a
separate task requiring yt/NumPy. No GPU/CUDA/MPS, FFTW, GSL, or Valgrind is used.

| PBS template | Allocation | Task |
| --- | --- | --- |
| cluster/build_stella_spock.pbs | One node, six cores, 16 GB, 24 wall hours | Build, Eve, opacity tables |
| cluster/run_stella_spock.pbs | One node, one core, 16 GB, 720 wall hours | Serial hydro only |

These are starting resource requests, not measured runtimes for a long model.
The templates use STELLA_CODE_DIR=/projectU/sneopane/OpenStella; change that
line if the checkout is elsewhere. Only the two job scripts need copying into
a separate submission folder. After editing the Python settings and syncing:

```bash
cd /projectU/sneopane/OpenStella
mkdir -p run_z37
cp cluster/build_stella_spock.pbs run_z37/build.pbs
cp cluster/run_stella_spock.pbs run_z37/run.pbs
cd run_z37
qsub build.pbs
```

Wait for successful build completion, then submit:

```bash
qsub run.pbs
```

Alternatively, PBS can submit the run with a success dependency:

```bash
build_job_id=$(qsub build.pbs)
qsub -W depend=afterok:$build_job_id run.pbs
```

Submit the run from your desired output parent directory. The default uses
the latest completed build; select build_dir explicitly when keeping multiple
model/configuration builds in use. Neither Python command is preceded by
mpirun: the builder invokes MPI internally, while the runner is serial.
Old filename/flag arguments, stage settings, and qsub STELLA_MODEL variables
are no longer used by the entry scripts.

In an interactive six-core allocation with modules loaded, launch the scripts
from the desired output parent directory in order:

```bash
python3 /projectU/sneopane/OpenStella/build_stella.py
python3 /projectU/sneopane/OpenStella/run_stella.py
```

A separate one-core allocation can launch the second command after the build
finishes; the prepared build must be accessible from that allocation.

## 4. Slurm submission

Use cluster/build_stella.slurm (six tasks) followed by
cluster/run_stella.slurm (one task), adding your site's required account and
partition options. Load matched GNU/MPI modules in the templates. Set the
builder's mpifc="ftn" if using a GNU Cray wrapper, and mpi_command for special
launcher options. Review time/memory requests. If copying templates out of
the checkout, set STELLA_CODE_DIR to the checkout path in both scripts.

## 5. Watch a run

From the submission directory, with output_dir="output":

```bash
qstat -u "$USER"
tail -f output/logs/opacity.log
tail -f output/logs/stella.log
tail -f output/run/strad/progress.tsv
```

Hydro logs appear after compilation, Eve, and table generation finish.
Progress columns are accepted step, physical age in seconds, accepted dt in
seconds, and proposed dt in seconds. Ctrl+C stops log viewing, not the job.

After hydro stops:

```bash
cat output/run_status.json
```

Successful completion requires the endpoint check, not just a Fortran exit
code. Results normally move into output/res/; active products are in
output/run/strad/. Build logs and eve.log are in output/logs/.

The default guards stop after 100 accepted steps below 1e-10 physical seconds
or 600 wall seconds without an accepted step. max_seconds is an optional
hydro-only wall cap, disabled by default. Scheduler limits still apply.
SIGTERM during monitored hydro stops the solver and preserves existing
periodic checkpoints; no fresh checkpoint is forced. Use `restart_stella.py`
explicitly after stopping; scheduler requeue and automatic retry are not implemented.

## 6. Compilation selections and their reasons

| Selection | Reason |
| --- | --- |
| GNU gcc/gfortran and matching mpif90 | The tested compiler/MPI combination; legacy compatibility flags are set explicitly |
| Trefor conf/all/all95 | Translate the .trf sources before Fortran compilation |
| Eve target `eve2` | Read imported FLASH-derived hyd/abn models |
| Hydro target `stella6y12m` | Tested serial Y12M solver, selecting begradsepOld.trf |
| Opacity target `inner` | Tested MPI table generator with inner-shell photoionization |
| zoneSample.inc | Grid template; zone count is set from the input; frequency_groups adjusts transport and observer dimensions |
| opacitySample.inc | Mixed-composition table layout, sampled at opacity_skip |
| Six opacity ranks | One rank per compiled age epoch |

The selected make targets are visible in build_stella.py. Their explanations
and checks are in tools/stella_workflow.py; full command construction is in
tools/run_stella_local.py.
Full make commands and flags are printed and recorded in the build logs;
the implementation is in tools/run_stella_local.py. Historical interactive
menus also offer other legacy templates/targets; those are different paths
and have not been validated here.

## 7. Physics and validation boundaries

The builder retains the physical FLASH age. It selects six opacity epochs
from max(1 day, snapshot age plus rounding margin) through at least max(100
days, requested endpoint). The legacy early-age/table-boundary branches
still apply; see the [opacity chapter](docs/reference/OPACITY_TABLES.md).

Set frequency_groups=40 for a fresh cheaper-grid comparison. The allowed
range is 40..200, with 100 the editable default. Every new preparation builds
matching executables and tables. Compare luminosity, emitted energy,
recombination-front history, and colors before using a cheaper grid for
production. A short local timing test found about 3.2x faster hydro at 40
than 100 groups for ages 332–400 s; it is not a Spock or long-run prediction.

Zero-Ni guards retain thermal-bomb heating if explicitly configured. The
converter's Ni/Co/Fe epoch reduction, remnant cut, and retained bound material
remain physical modeling questions; see the mapping audit in the manual.

The source has passed short real GNU build/Eve/opacity/hydro checks and fast
Python regressions. PBS/Slurm scripts were locally syntax-checked, not
submitted remotely. No full 300-day light curve has been validated here.
