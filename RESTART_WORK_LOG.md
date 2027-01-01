# STELLA restart work log — 31 December 2026 (Asia/Taipei)

## Shutdown handoff

The user needs to shut down the laptop now. Do not start a production run on
resume without their instruction. No production simulation was started in this
session. The original stopped run and its checkpoints are preserved. The new
code, a matching corrected solver, and validation evidence are on permanent
disk, not dependent on /tmp. Nothing was committed to Git.

## Original run and recoverable point

- Repository: `/home/sudarshan/research_utk/OpenStella`.
- Original run: `/home/sudarshan/research_utk/OpenStella/output`.
- Model: `z37_2575_0490_comb02_v100`; 411 zones, 40 frequency groups,
  observer frequency capacity 70; radioactivity disabled.
- Original `run_status.json`: exit -15, last progress step 1238 at
  1219.584929529267 physical seconds.
- Last saved checkpoint: step 1000 at **1011.8363842660882 physical seconds**.
  A restart must roll back 238 accepted steps (about 207.75 physical seconds).
- Original requested endpoint: 20 absolute days. Prepared opacity covers up to
  300 days. Endpoints are absolute ages, not extra durations.
- Original checkpoint set is one complete record each in `.prf`, `.crv`, `.dep`,
  `.flx`; never delete these files or replace them with the uncorrected trials.
- Source checkpoints and old text products were not overwritten. One early
  direct invocation in the original directory stopped immediately at the
  existing `.res` STATUS='NEW' check; subsequent execution used isolated copies.
- Exact source hashes/status and corrected test statuses are in
  `/home/sudarshan/research_utk/Output_OpenStella/restart_validation_20261231/validation_summary.json`.

## Confirmed bugs and fixes

1. **Fresh-output collision:** direct relaunch raises `Fortran runtime error:
   Cannot open file ...res: File exists` because the main program opens `.res`,
   `.bm`, and `.swd` with STATUS='NEW'. The restart wrapper creates a NEW runtime
   folder containing inputs and checkpoint histories, not old text diagnostics.
2. **Backward scheduled output:** the main loop resets TOO/KO to the first
   prescribed time. The legacy trial requested output at 864 seconds even though
   the restored state was at 1011.836384 seconds. This uses the current predictor
   outside its valid interpolation interval and can produce invalid profiles.
   The wrapper removes scheduled times <= checkpoint proper time. This
   conservative cutoff can omit samples in the short proper/observer R/c gap.
3. **History reader silently missing:** src/stradio.trf called the Trefor node as
   `<*readcurve : *>` (space before colon). The generated Fortran rc branch was
   empty! Simulation evolution appeared successful but `.crv/.dep/.flx` were
   overwritten from the beginning, while `.prf` appended. A second restart then
   correctly failed checkpoint-count validation. The source fix uses
   `<*readcurve: *>`. The reader now explicitly closes/reopens curve, deposition,
   and flux streams at POSITION='APPEND' after reading. Read/reopen errors fail
   explicitly. The executable contains marker `STELLA_RESTART_IO_V1`.
4. **Debug/step accounting:** restart budgets are additional steps, rounded by
   legacy MBATCH. The wrapper moves NDebug past saved step + budget + batch,
   and shared completion reporting includes saved step/batch rounding.

## Code and documentation changed

- `restart_stella.py`: editable settings and one-core restart entry point.
- `tools/stella_restart.py`: isolated staging, GNU record/layout checks, matching
  four-file record counts, finite/physical state checks, curve/flux batch/time
  checks, input/binary provenance, old-output schedule skipping, corrected-binary
  guard, optional matching restart_build_dir.
- `src/stradio.trf`: corrected Trefor node reference and append positioning.
- `tools/stella_workflow.py`: resumed step-limit classification.
- `tests/test_stella_restart.py`: corruption, dimensions, paired histories,
  schedule, staging/source preservation, and binary reuse regression checks.
- README, CLUSTER_RUN_GUIDE, docs/USER_GUIDE and reference settings/troubleshooting;
  settings generator updated to include restart settings.
- Existing user changes in tests/test_stella_runner.py, snec_workflow/, and other
  initially untracked files were left intact. Do not attribute them to this fix.

## Corrected solver saved for this exact existing run

`/home/sudarshan/research_utk/OpenStella/.stella_builds/z37_2575_0490_comb02_v100_40g_20261231_034319_474085_restartfix`

This was made from a separate copy of the exact original completed build.
Only src/stradio.trf was replaced/recompiled and the serial hydro executable
relinked with the original objects and GNU flags. Scientific objects, model,
grid, composition, and opacity are unchanged. The old build and latest.json
were not replaced. Initial model .mod files and relocated include links were
saved into the permanent corrected folder. restart_patch.json records its
origin. Existing older binaries must NOT be used for the new restart command:
set restart_build_dir to this corrected build. New full builds from the patched
checkout include the I/O fix automatically.

## Validation completed

- Python restart/runner regression tests: 31 passed at the last full check;
  final check output is saved alongside this log in validation evidence.
- Corrected executable compiled and linked successfully. Generated Fortran was
  inspected: rc now contains real read loops and explicit append opens.
- Corrected restart 1: saved step 1000 -> step 1010, physical age
  1016.111268164411 s, exit 0, requested endpoint 1016 s reached.
- All four output checkpoint files retained their original byte prefixes;
  resulting counts matched (three records each), parser validation passed.
- Corrected restart 2: used the result of corrected restart 1 as its source;
  step 1010 -> step 1018, physical age 1020.03352121558 s, exit 0, requested
  endpoint 1020 s reached. All four files had five matching records afterward.
- Permanent test folders:
  `/home/sudarshan/research_utk/Output_OpenStella/restart_validation_20261231/stella_restart_io_fixed_smoke`
  `/home/sudarshan/research_utk/Output_OpenStella/restart_validation_20261231/stella_restart_io_second_smoke`
- An EARLIER uncorrected-binary diagnostic reached step 1277 at 1225.529973 s
  (beyond the original stopping age), but it lost prior curve history. It is
  evidence that evolution can continue, NOT a valid complete resumed dataset.
  Its log is saved as uncorrected_extended_diagnostic.log. The corrected solver
  has not yet been tested to that later age; laptop shutdown took priority.

## Exact command after reboot, when the user is ready

The prepared launcher is saved permanently. It resumes ORIGINAL output/ from
step 1000 into a new output_restart/ and retains the original 20-day target:

```bash
python3 /home/sudarshan/research_utk/Output_OpenStella/restart_validation_20261231/resume_after_shutdown.py
```

This starts a potentially long simulation; it was NOT run during shutdown
handoff. Do not run it just to inspect the log. It refuses an existing
output_restart directory rather than overwrite data. Choose a different new
destination if needed. No Eve run, MPI opacity generation, or recompilation is
required for this already-saved compatible corrected build.

## Limits and next validation work

This is a **legacy cold restart**, not a complete exact solver-state restore.
The active initializer forces JSTART=0; profile records contain Y(:,1), not the
full multistep history or Eddington interpolation history. Startup recomputes
radiation factors. Do not claim bit-for-bit/scientific equivalence. Compare an
uninterrupted calculation and a corrected interrupted/restarted calculation at
common physical times: luminosity, energy balance, temperature, radius/velocity,
and shock structure. Include a longer corrected test past the original stopping
age and additional representative models before production validation.

Supported: standard GNU serial runner layout (4-byte little-endian record
markers/int/logical, 8-byte state reals, NVARS=3, MAXDER=4, Natom=15), CONV=F,
Givdtl=F, negative normal-run NSTA/NSTB, positive prescribed output schedule.
Torn/truncated/mismatched checkpoint sets are refused rather than repaired.
No forced checkpoint on SIGTERM, no automatic scheduler requeue, and no automatic
rollback to a previous consistent batch have been implemented. SIGKILL can
leave a partial final checkpoint. Text diagnostics are new-segment-only;
binary curve/flux history is retained with the corrected solver.

For a truly exact restart, implement a versioned full integrator/radiation state
checkpoint plus output cursor and atomic/committed companion-file handling.
