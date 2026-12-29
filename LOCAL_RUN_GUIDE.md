# Running this OpenStella checkout locally

The [user and developer guide](docs/USER_GUIDE.md) covers source organization,
physics, inputs, opacity tables, and outputs. The notes below preserve the
local diagnostic workflow and its historical run settings.

For new production/cluster runs, use [CLUSTER_RUN_GUIDE.md](CLUSTER_RUN_GUIDE.md)
and `run_stella.py`. The Ni56 floor discussed in the historical diagnostic
below has now been removed in the source, and a zero-Ni heating path was added.
The earlier diagnostic result is unchanged: it used the source before this fix.

The source is already checked out in `/home/sudarshan/research_utk/OpenStella`.
Its Git remote is `https://github.com/sudarshanphy/OpenStella.git`.
The local audit on 2026-12-29 used GCC/GFortran 15, GNU Make, Open MPI,
Python 3, NumPy, h5py, and yt, all already available on this machine.

## One command for a fresh model run

From any directory:

```bash
python3 /home/sudarshan/research_utk/OpenStella/tools/run_stella_local.py \
  --model z37_2575_0490_comb02 \
  --input-dir /home/sudarshan/research_utk/OpenStella/z37_model/generate_input \
  --work-dir /home/sudarshan/research_utk/Output_OpenStella/z37_0490_fresh
```

Choose a **new** work directory. The helper refuses to overwrite an existing
directory during preparation. It copies the source and inputs there, sets
`Mzon` to the `.hyd` zone count, compiles Trefor and STELLA, prepares the
binary initial model with Eve, computes six opacity tables, and runs STELLA.
Opacity generation uses six local MPI processes; STELLA itself uses one process.

The default preserves the checkout's `src/opacity.inc` and the supplied `.dat`
settings. The only hydrodynamic source addition is an accepted-step telemetry
file in the copied source. The original source, input times, velocities, and
solver tolerances are preserved.

The watchdog stops the child process if:

- 100 consecutive accepted steps are shorter than `1e-10` **seconds**;
- no step is accepted for 180 seconds of wall time;
- telemetry becomes nonfinite; or
- the hydrodynamic phase reaches 1,800 seconds of wall time.

These are diagnostic limits, adjustable with `--small-dt`, `--small-dt-steps`,
`--stall-seconds`, and `--max-seconds`. A watchdog stop is not a completed
30-day simulation. Check `run_status.json`, the last telemetry row, and the
solver log together: legacy Fortran `STOP` can return exit code zero on failure.

To run the phases separately, use the same arguments with `--stage prepare`,
then `--stage opacity`, then `--stage run`. Do not run concurrent models in
the same work directory.

## Files to inspect

All paths below are inside the chosen work directory:

| File | Purpose |
| --- | --- |
| `setup.json` | Source commit, model, start time, and build setup |
| `logs/trefor-build.log` | C preprocessor build |
| `logs/stella-build.log` | Eve and STELLA build |
| `logs/opacity-build.log` | MPI opacity generator build |
| `logs/eve.log` | Preparation of the binary initial model |
| `logs/opacity.log` | Six opacity-table workers |
| `logs/stella.log` | Hydrodynamic solver output |
| `run/strad/progress.tsv` | Step, time in seconds, accepted dt in seconds, next dt in seconds |
| `run_status.json` | Process exit or watchdog stop reason |
| `res/` | Final products moved here by STELLA on normal exit |
| `run/strad/` | Active products, and products left after an interrupted run |

Monitor the physical timestep with:

```bash
tail -n 5 /home/sudarshan/research_utk/Output_OpenStella/z37_0490_fresh/run/strad/progress.tsv
```

The console's raw `Hu`/`Hused` quantities use internal time units. Do not
interpret those raw numbers as seconds. Telemetry multiplies by `Utime`.

### What controls the timestep in this z37 test?

The Gear integrator uses `EPS = 0.001` and a scaled error norm. Its `MAXER`
diagnostic identifies the variable with the largest scaled estimated error
(`strad/stiffbghY12m.trf`, around line 711). In the 500-step sample ending at
step 1639, 94.2% of these indicators were indices 416 through 421. With 415
zones, those indices are the velocities of zones 1 through 6. The immediate
constraint in that sample was therefore inner-zone velocity accuracy.

`YMAX = max(abs(Y), FLOOR) * Wacc` supplies the error scale for the
hydrodynamic variables (`strad/stradsep5tt.trf`, around line 774). Rapidly
changing velocities, including velocities crossing zero, can make this
constraint restrictive. A negative velocity by itself does not impose a
smaller step. The input's `HMAX = 50000` seconds is much larger than the
accepted steps in this test and is not the active cap.

One timing sample took 11 accepted steps in 8.0006 wall seconds, about
0.73 wall seconds per step, while advancing by 11.0035 physical seconds.
This is a measured local rate, not a prediction for the entire 30-day run:
both accepted dt and computational cost can change.

## The FLASH-X conversion scripts

The z37 scripts are in `z37_model/generate_input/`:

- `hyd_flashx_to_stella.py` writes hydro data without combining zones.
- `abn_flashx_to_stella.py` writes the matching composition.
- `combined_hyd_flashx_to_stella.py` merges selected hydro zones.
- `combined_abn_flashx_to_stella.py` merges the matching abundances.

The corresponding s15 scripts are in `s15_model/generate_input/`.
These scripts use NumPy and yt, and read `SpeciesList.txt` from the current
directory. Run a matching pair from its `generate_input` directory:

```bash
cd /home/sudarshan/research_utk/OpenStella/z37_model/generate_input
python3 combined_hyd_flashx_to_stella.py
python3 combined_abn_flashx_to_stella.py
```

Those commands **overwrite the output names embedded in the scripts**.
Both combined scripts currently select checkpoint 0490, `ncombine = 2`,
and the inclusive preserve range `(0, 96)`, which retains 97 original zones.
Set checkpoint, output stem, selection criterion, combining factor, and
preserve ranges consistently in both scripts before converting another model.

The uncombined scripts currently target checkpoint **0490** too; their output
names therefore differ from the checked-in `0487` input names.

The supplied 0490 combined hydro and abundance files were independently
regenerated from the supplied checkpoint during this audit. Both matched
byte for byte. The scripts assume radial ordering; both supplied z37
checkpoints were checked and are radially ordered. Future AMR data should be
explicitly sorted, with the same ordering applied to every field.

## Initial time: what should match FLASH-X?

The **first number of the `.hyd` header** is the physical initial time in
seconds. It comes from the checkpoint's `time` parameter.

| Model | FLASH-X time (seconds) | Saved `.hyd` time (seconds) | Zones |
| --- | ---: | ---: | ---: |
| `z37_2575_0487` | 232.2465674625719 | 232.246567 | 728 |
| `z37_pv_2575_0487` | 232.2465674625719 | 232.246567 | 728 |
| `z37_2575_0490_comb02` | 332.24647386500646 | 332.246474 | 415 |

The tiny differences are output rounding. None of these headers is zero.
For this already evolved FLASH-X material, retain its checkpoint time.

Eve reads the header in `eve/evesn2.trf` and stores
`t = timeStart * expfac / Utime`. The supplied `sn2.eve` uses `expfac = 1`,
so the physical time is preserved. STELLA reads this time from the Eve model.
The audit confirmed `time = 332.246474` in `logs/eve.log` and nonzero start
time in the actual hydrodynamic telemetry.

`TcurA = 0` in `.dat` does **not** reset the initial model time. The `tstart`
on the `AMHT / EBurst / tBurst / tstart` line is the thermal-bomb start
parameter; it is also not the FLASH-X model clock. The supplied explosion
energies are zero, appropriate for testing continuation without adding a bomb.
`TcurB = 30` is the requested stopping time in days, and `NSTMAX = 36000`
is an independent step limit.

## Issues found before changing any physics

1. Trefor's legacy C needs `CCOPT=-std=gnu89` with GCC 15.
2. The scripts reference a missing `trefor/.trfrc`. The helper uses the supplied
   `trfrc.castor` with normalized line endings, locally in the build directory.
3. The main makefile needs `SYSTYPE=gfortran` when invoked directly.
   It also uses `.IGNORE`, so a successful `make` exit alone is insufficient.
   The helper checks logs and the final executables.
4. Modern GFortran needs legacy compatibility flags. The helper uses
   `-std=legacy`, `-fallow-argument-mismatch`, and unrestricted fixed line length.
   The 132-column alternative produces padded continued string literals here.
5. Fortran opacity modules need an explicit build order. The helper builds
   those modules before the MPI opacity generator.
6. Even `argmodelGF_local.sh` currently uses `srun`; `srun` is not installed
   on this workstation. The helper uses local `mpirun`.

## Physical and mapping concerns to assess separately

The 415-zone pair is structurally consistent: 415 hydro rows and abundance
rows, finite values, positive shell masses/densities/temperatures, increasing
radii, and abundance sums within about `1e-9` of one. Hydro geometry and
shell masses agree within rounding.

The combined conversion chooses the **first** cell satisfying `velx > 1e6`
cm/s, then retains **all** cells outside it. It does not filter every retained
cell by velocity or energy. The retained original FLASH-X tail has 644
negative-total-specific-energy cells, with about 16.5682 solar masses under
the script's energy definition; the merged model has 184 inward-moving zones.
Those observations do not establish the cause of a solver failure. Do not
drop bound cells or clamp velocities merely to make a run proceed: that
would change the physical model and its mass/energy budget.

Other mapping limits:

- The converter assigns a mass-weighted cell velocity to STELLA's outer
  zone-boundary velocity position; it does not reconstruct face velocities.
- Cell temperatures are mass averaged, without an EOS-based internal-energy
  conservation step when merging.
- Eve enforces a `1e-6` Ni56 mass-fraction floor, even though the input Ni56
  mass is only about `2.33e-16` solar masses in this model.
- The checked-in `opacity.inc` uses `@skip = Mzon/2`. For 415 zones it samples
  compositions at zones 1, 208, and 415. This is a coarse homogeneous-test
  setup. It is preserved for the reproduction. For a separate stratified
  production test, choose a new work directory and explicitly pass
  `--opacity-template /home/sudarshan/research_utk/OpenStella/src/opacitySample.inc`.
  That template uses every fourth zone and requires more opacity computation.

The saved s15 `new3_1718_comb02` output stops at exactly its configured
36,000-step limit, around observer day 100.254, short of the requested day 300.
That is evidence of a step-limit stop for that saved run, not evidence that
the z37 case has the same failure.

That saved s15 `.res` also records `PROPER T = 0` for step zero, whereas the
current `s15model_new3_1718_comb02.hyd` header is 443993.042 seconds. Thus the
historical saved run and the current input have inconsistent initial times.
The available files do not establish which historical edit or executable
caused that difference. The fresh z37 rerun retains its nonzero FLASH-X time.

