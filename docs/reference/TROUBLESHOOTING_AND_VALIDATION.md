# Troubleshooting and validation

[Guide contents](../USER_GUIDE.md) · [Opacity reference](OPACITY_TABLES.md)

## 1. Find the phase that failed

| Symptom | Evidence to inspect | Likely action |
| --- | --- | --- |
| Python rejects an input | Terminal message, original `.hyd/.abn/.dat` | Correct the mapping or paired filenames; do not bypass validation to hide malformed cells |
| Compiler missing or incompatible | `logs/*build.log`, compiler/module versions | Load a matching GNU/MPI environment |
| Make appears successful but executable missing | Full build log, generated `.f`, expected `.exe` | Some legacy recipes ignore errors; find the first real compiler error |
| Eve stops | `logs/eve.log`, copied `run/eve/sn2.eve`, initialized `.rho/.xni` | Check format, physical scales, composition, inner boundary, and model name |
| MPI launcher fails | `logs/opacity.log`, allocation size, MPI wrapper | Use six ranks and the site's supported launcher/plugin |
| Opacity generator rejects negative elapsed time | Table age and initialized model age | Regenerate with epochs later than the snapshot; preserve physical age |
| Tables exist but STELLA fails to read them | Grid dimensions, compiler, names, `.1` files | Rebuild all components and regenerate tables in a fresh directory |
| Solver exits before requested age | `run_status.json`, final progress, full log | Distinguish step budget, numerical failure, and watchdog/scheduler stop |
| Light curves missing after interruption | `run/strad/` as well as `res/` | Final post-processing may not have run; preserve raw products |
| Curves shifted by days | `.hyd` clock, observer-time conventions, plotting offsets | Remove a historical plotting offset if the physical age is already retained |

GNU argument-mismatch allowances and legacy language flags in the runner are
build compatibility settings. They are not evidence that an arbitrary compiler
or MPI combination has been validated. Save the exact build logs.

## 2. Interpreting the monitor

`run_status.json` records the process exit code, stop reason, elapsed wall
seconds, and the last physical progress record. Common reasons are:

| Reason | Meaning |
| --- | --- |
| `requested_end_time_reached` | Successful process exit, no detected fatal solver marker, endpoint reached |
| `step_limit_reached` | Accepted-step budget exhausted before endpoint |
| `solver_failure` | A recognized fatal solver marker was detected in the log |
| `sustained_small_timestep` | Default: 100 consecutive accepted steps smaller than `1e-10` physical seconds |
| `no_accepted_step_timeout` | Default: 600 wall seconds without a new accepted step |
| `nonfinite_progress` | NaN or infinity detected in telemetry |
| `wall_time_limit` | Explicit `max_seconds` cap reached |
| `signal_SIGTERM` / `signal_SIGINT` | Monitor received a termination/interruption signal |
| `process_exit` | Process ended without another classification; inspect exit code, endpoint and logs |

The top-level command returns zero only for its successful endpoint check;
an early hydrodynamic stop returns two. Build/preparation failures may exit
before hydrodynamic status exists. A successful return from the Fortran
program by itself is insufficient: legacy `STOP` statements may return zero.

If a single implicit solve legitimately takes longer than the watchdog,
increase `stall_seconds` based on measured timings. The monitor does not
know whether an unaccepted step is making progress internally. Increasing
a guard threshold does not repair a failing solve.

## 3. Why a timestep can be small

The integrator selects a timestep from nonlinear convergence, estimated local
error, order history, configured bounds, and changing gas/radiation states.
There is no fixed “half-second timestep.” Initial steps can be extremely
small because the startup step is derived from `HMIN`; this differs from
a persistent collapse later in the calculation.

Inspect accepted versus proposed timesteps and the log's error information.
`MAXER` identifies an internal equation index, not a direct physical cause.
For the current three hydro variables, velocity indices lie from `Nz+1`
through `2*Nz`. In the bounded 415-zone diagnostic, indices 416–421 dominated
a sampled late interval: the error control was concentrated in the innermost
velocity equations. `HMAX=50000 s` was not the active limit in that interval.

Negative velocity is permitted by the input validator and is not itself
a timestep rejection condition. Convergence, compression, steep gradients,
or inner-boundary behavior associated with inward motion can still limit
the timestep. Zeroing inward velocities changes the physical model and its
kinetic energy; it is not a general numerical fix.

Do not raise `EPS`, change accuracy floors, or alter viscosity solely to
obtain a desired timestep without a convergence and shock-resolution study.
The numerical floors used by error control are distinct from Eve's 2000 K
initial temperature clip and the removed Ni56 abundance floor.

Fewer frequency groups reduce radiation unknowns and can lower per-step cost.
They do not guarantee larger accepted steps when hydro equations control
the error. The [frequency-grid procedure](PHYSICS_AND_NUMERICS.md) requires
a fresh build and matching opacity tables, followed by a convergence test.

## 4. Mapping and opacity consistency

Keep the FLASH physical age, density, radii, velocities, thermodynamic state,
composition, and remnant cut mutually consistent. Verify the initialized
Eve model, not just the ASCII input: Eve normalizes composition, reconstructs
masses, modifies the first velocity, and clips initial temperature.

For shock-breakout studies, map while the shock remains well inside the
optically trapped regime. Compare optical depth ahead of the shock with
`c/v_shock`; do not prescribe a universal number of seconds before breakout.
Spatial resolution and the quality of the FLASH radiation state also matter.
Repeat the handoff at more than one suitable epoch to measure sensitivity.

The six opacity epochs depend on age through expansion opacity and abundance
evolution. The runner chooses safe generation bounds, but early/outside-table
runtime branches have legacy behavior; they do not simply extrapolate every
quantity in age. Read the [table chapter](OPACITY_TABLES.md) before assuming
that changing the initial clock is harmless.

Composition sampling is another independent approximation. In particular,
the legacy generator/loader has a nondivisible tail-sample discrepancy
described in that chapter. `opacity_skip=1` avoids that particular mismatch
and resolves every mixture, at greater generation and storage cost. Compare
it or a finer stride with the default four for the regions of interest.

Ni-rich FLASH imports need an explicit audit of the Ni/Co/Fe epoch convention;
the current reduced input does not preserve arbitrary initial Co56. In a
deliberately non-radioactive experiment, `no_decay=True` removes Ni56 and bypasses
radioactive heating/deposition. The artificial Ni56 floor is removed in both
radioactive and non-radioactive runs.

## 5. Restarts and scheduler stops

Use `restart_stella.py` to continue a stopped run into a **new** directory.
Edit its SETTINGS, for example:

```python
"source_dir": "output",
"output_dir": "output_restart",
"restart_build_dir": None,  # Older binaries need a compatible corrected build here.
"end_days": None,  # Retain the original absolute stopping age.
```

Then run `python3 restart_stella.py` in a one-core allocation. The source
solver must have stopped, and its `run_status.json` must exist. No compilation,
Eve initialization, or opacity generation is required when the solver already
has the restart I/O fix. For an older solver, set `restart_build_dir` to a
completed corrected build with identical effective inputs, dimensions, and
physics. A compatible corrected build was saved locally during this session;
see [the detailed handoff log](../../RESTART_WORK_LOG.md). An explicit endpoint
must be later than the checkpoint and inside the prepared opacity coverage.
The original run remains unchanged; restart output lives in its new folder.

The implementation in [stella_restart.py](../../tools/stella_restart.py):

- Copies the stopped run's initial model, Ni distribution, controls, grid
  metadata, and opacity tables, independently of the latest build. Uses its
  executable when corrected, or validates/copies a compatible corrected solver
  from `restart_build_dir`. Uncorrected binaries are rejected.
- Requires a complete `.prf/.crv/.dep/.flx` set. Checks record markers, matching
  batch counts, compiled dimensions, state finiteness, and curve/flux times.
  Truncated or inconsistent sets are rejected; automatic rollback of a torn
  checkpoint is not implemented.
- Sets normal-run `NSTA/NSTB` to read the last profile and continue normal
  checkpoint output. Moves the Jacobian debug threshold beyond the resumed
  step budget. `max_steps` is an additional budget, rounded by legacy MBATCH.
- Starts fresh text diagnostics, avoiding the Fortran `STATUS='NEW'` collision
  with an existing `.res`, `.bm`, or `.swd`. Existing binary curve/flux history
  is retained; `.swd`, `.res`, balance, and progress diagnostics belong to the
  new segment and are not merged with old text diagnostics.
- Skips prescribed output times at or before checkpoint **proper** time to
  prevent the legacy `%ALO` loop from extrapolating backward. Since observer
  time is earlier by R/c, this conservative cutoff can omit scheduled samples
  in that short interval. Regular step/flux diagnostics continue normally.
- Writes `restart.json` with source path, saved step/time, checkpoint hashes,
  executable hash, and the continuation method.

Supported: standard GNU serial runner builds with four-byte little-endian
record markers/integers/logicals, eight-byte state reals, NVARS=3, MAXDER=4,
Natom=15, CONV=F, Givdtl=F, normal negative NSTA/NSTB, and the runner's standard
positive prescribed-output schedule. Other formats/configurations are rejected.
Do not delete `run_status.json` or relaunch the executable in the original folder.

This is a **cold continuation**, not an exact solver-state restore. The active
`begradsepOld.trf` forces JSTART=0, and [stradio.trf](../../src/stradio.trf)
saves Y(:,1), not the full multistep history or Eddington interpolation state.
The solver recalculates radiation factors during startup. Avoid claiming
bit-for-bit equivalence or accepting production light curves without comparison
to uninterrupted evolution at common physical times, including energy balance,
luminosity, temperature, and shock structure. An exact restart would additionally
need a versioned checkpoint containing the integrator/radiation state and output
cursor, with a consistent committed set of companion files.

Validation on 31 December 2026 used a copy of the stopped 411-zone, 40-group
z37 run in `output/`. Direct relaunch reproduced `Cannot open file ...res:
File exists`. Unfiltered legacy continuation also requested output at 864 s,
earlier than its 1011.836384 s checkpoint. A diagnostic continuation reached
step 1277 at 1225.529973 s, but inspection then exposed loss of old curve history:
Trefor silently omitted `<*readcurve : *>` because of the space before `:`.
The fix changes that reference to `<*readcurve: *>` and explicitly reopens all
three output histories in append position after reading. The corrected solver
continued step 1000 to 1010, preserved the original byte prefixes of all four
checkpoint files, then continued that result again to step 1018. Both corrected
runs exited with code 0 and passed their endpoint and checkpoint-consistency
checks. Python corruption/staging/runner checks also passed. These are
operational restart tests, not a scientific equivalence certification.

During monitored hydro, SIGTERM is forwarded to the solver process group.
The monitor retains existing periodic checkpoints and records its reason;
it does not ask the Fortran solver to write a new checkpoint. SIGKILL cannot
be caught. Leave sufficient queue time for normal termination and output
processing, and keep a margin for initialization/table generation.

## 6. Validation before a long scientific run

| Comparison | Quantities to compare |
| --- | --- |
| Finer hydro zoning and inner cut | Shock/velocity structure, luminosity, mass/energy budget, fallback sensitivity |
| Finer opacity composition stride | Luminosity, recombination front, photospheric radius, opacity transitions |
| Frequency grid, e.g. 40 versus 100 actual groups | Per-step wall time, bolometric curve and integral, colors, front position |
| Accuracy controls | Luminosity, energy drift, front timing, accepted-step/rejection behavior |
| Multiple FLASH handoff ages | Initial transient, energy conservation, later common-time solution |
| Longer output cadence coverage | Resolution of breakout/plateau transitions and complete final-age products |
| Chosen radioactivity treatment | `.xni`, volume heating, deposition, total source energy |

Set acceptable scientific differences before choosing the cheaper setup.
Comparisons should use common physical conditions and time conventions.
For a recombination interpretation, inspect ionization energy and neutral
fractions as well as luminosity. No-decay is not synonymous with a luminosity
powered exclusively by recombination.

Retained bound/inward-moving material deserves special attention in a weak
explosion. This fixed inner Lagrangian boundary does not model accretion onto
the central remnant. Late-time LTE, limited opacity-grid temperatures, and
coarse frequency resolution also constrain interpretation.

## 7. What has actually been tested here

The local audit and bounded run used `z37_2575_0490_comb02`: 415 zones and
initial age `332.246474 s`. The earlier 1800.52-wall-second diagnostic reached
`3069.6455196 s` in 3104 accepted steps. Its final accepted timestep was
`1.1641 s`, with `1.2817 s` proposed next. It ended by the requested wall cap,
without a detected solver crash. The average was about 0.580 wall seconds
per step for that run and machine; it is not a forecast for hundreds of days.
That historical reproduction used the old Ni floor and coarser opacity setup.

Subsequent checks verified:

- Twenty-two Python regressions for input validation, zero-Ni composition handling,
  output schedules, opacity age coverage, debug limits, grid selection, and
  build/run isolation, readiness and opacity coverage checks, settings path
  resolution, invalid settings, obsolete CLI rejection, and task order.
- A real short zero-Ni 415-zone full-pipeline run, reaching its deliberately
  tiny endpoint in five steps, with zero initialized Ni and normal completion.
- A separate driver linked to the actual Fortran heating/deposition routines:
  zero radioactive sources at zero Ni, retained thermal-bomb heating, and
  retained heating at trace nonzero Ni.
- Eve's trace-Ni profile after removal of the floor, matching the normalized
  supplied abundance to floating-point precision.
- Compilation of a 300-day setup with stride four, six epochs covering
  1–300 days, and 76 prescribed output times.
- Monitor SIGTERM handling and Slurm shell syntax.
- A 40-group full build and short evolution test, using coarse composition
  sampling for speed: six binary opacity headers each report 40 groups, the
  observer header contains 69 frequencies, and hydro reaches its tiny endpoint
  in five accepted steps. This is not a luminosity-convergence benchmark.
- The settings-based refactor was checked through fresh file preparation,
  compilation, Eve, opacity generation, and a no-argument Python entry point
  that completed the same deliberately short five-step evolution.
- The two-script split was checked with a fresh no-argument build, verifying
  that build_complete.json existed while no hydro progress/status existed,
  followed by the independent run script completing five hydro steps. The
  fixture used 40 groups and coarse composition sampling to keep it short.

The local output directory contains the detailed diagnostic and smoke-test
artifacts. These checks do **not** constitute a completed 300-day run, cluster
submission, validated gray mode, or completed frequency-convergence study.

Fast checks from the checkout root:

```bash
python3 -m unittest discover -s tests -v
python3 tools/update_settings_reference.py --check
bash -n cluster/run_stella.slurm
git diff --check
```

The [Fortran driver](../../tests/verify_radioactivity.trf) requires the
matching generated includes, objects, and Trefor preprocessing from a prepared
build; it is not a standalone Python test. Preserve its recorded build/run
results when repeating the source-level heating checks.

The lean-runtime layout was checked by staging a genuine 415-zone/40-group
build into a fresh run folder and completing five hydro steps. Tests cover
independent controls, no source-tree copies, latest-build selection, and
preserving the previous selection after a failed build. This does not
validate a full 300-day light curve.

If startup reports `End of file` while opening opacity files with shortened
names (for example `z371`), check `run/strad/strad.1`. STELLA reads only 160
characters of its filename record. Wide template spacing used to truncate
long model names. The Python workflow now writes a compact record during
initialization and run staging, including for older cached builds. Existing
opacity tables can be reused; no rebuild is needed for this filename fix.
