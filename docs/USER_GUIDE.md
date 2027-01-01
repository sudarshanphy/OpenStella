# OpenStella user and developer guide

**Scope:** this repository's GNU build, FLASH-X input workflow, and
`xstella6y12m.exe` configuration. Audited on 29 December 2026 against the
source and the build_stella.py/run_stella.py workflow. This is a guide to this checkout,
not an assertion that every STELLA distribution has the same options.

The repository already contains valuable historical notes in
[`README`](../README) and [`readme.stella`](../readme.stella). Those notes mix
different versions, directory layouts, executables, and experimental branches.
This guide identifies the path actually built here and separates current
behavior from historical possibilities.

## Contents and reading paths

| Chapter | What it answers |
| --- | --- |
| [Repository and source map](reference/REPOSITORY_AND_SOURCE.md) | Which directory contains what? Which routines run? Where should I edit? |
| [Physics and numerical methods](reference/PHYSICS_AND_NUMERICS.md) | Which equations and approximations are used? How are recombination and decay handled? |
| [Inputs and configuration](reference/INPUTS_AND_CONFIGURATION.md) | What do `.hyd`, `.abn`, `.dat`, `.eve`, and `.1` files contain? What are their units? |
| [Settings reference](reference/SETTINGS.md) | Build-time and runtime settings, generated from both SETTINGS dictionaries |
| [Opacity tables and grids](reference/OPACITY_TABLES.md) | What is tabulated, how is it stored/interpolated, and why does age matter? |
| [Outputs and analysis](reference/OUTPUTS_AND_ANALYSIS.md) | How do I obtain luminosity, colors, profiles, and trustworthy time axes? |
| [Troubleshooting and validation](reference/TROUBLESHOOTING_AND_VALIDATION.md) | What limited a run? How do I check a long recombination calculation? |
| [332-second FLASH mapping audit](reference/FLASH_MAPPING_AUDIT.md) | What velocity assumptions, cuts, and merging effects are present in z37? |

**First run:** read the quick start below, then inputs, opacity tables, and
outputs. **Code modification:** start with the source map and numerical-method
chapter. **A 100–300 day recombination study:** also read the handoff,
energy-budget, convergence, and late-time limitations sections.

## 1. What this code does

STELLA evolves a one-dimensional, spherically symmetric, Lagrangian gas model
together with frequency-dependent radiation. In this build the main
hydrodynamic unknowns are zone-interface radius and velocity, zone matter
temperature, and radiation moments in the outer transport region. The hot,
optically thick interior can be treated with equilibrium diffusion; the
outer region carries multigroup radiation variables.

Typical products are bolometric luminosity, approximate broadband magnitudes,
a coarse spectral energy distribution, hydrodynamic profiles, and energy
diagnostics. A coarse multigroup spectrum is not a high-resolution or full
non-LTE spectral-synthesis result. The original comparison paper explains
why multigroup radiation hydrodynamics is useful before homologous expansion
and when radiation decouples from matter.
[Blinnikov et al.](https://arxiv.org/abs/astro-ph/9711055)

The current Python wrapper is specifically a **continuation workflow for
already evolved FLASH-X profiles**. It requires positive initial age and
valid shell masses. This is narrower than every model type historically
accepted by STELLA: a legacy at-rest progenitor or the bundled toy model may
need the older workflow rather than this validator.

## 2. First run on a cluster

Edit SETTINGS at the top of build_stella.py to select model_file,
frequency_groups, no_decay, opacity_skip, and the planned end_days (300 by
default). Build-time choices determine the binary layout and opacity tables.
Edit SETTINGS in run_stella.py to choose a new output_dir and runtime controls;
choose max_steps, and optionally override end_days inside the prepared opacity
coverage. Its default end_days=None retains the builder's planned endpoint.

In a compute allocation with the compiler/MPI modules loaded:

```bash
python3 build_stella.py
python3 run_stella.py
```

Wait for successful build completion before launching the second command.
The first prepares, compiles, runs Eve, and makes tables using six MPI ranks;
the second runs serial hydro using one core. Both scripts take no arguments.
Shared validation and monitoring live under tools/, keeping the two entry
scripts short and making their task order visible.

On Spock, submit cluster/build_stella_spock.pbs (six cores), then
cluster/run_stella_spock.pbs (one core), from the same submission directory.
The build writes build_complete.json only when ready; the run script requires
it. The templates refer to /projectU/sneopane/OpenStella for the code; adjust
that line if installed elsewhere. See the [cluster guide](../CLUSTER_RUN_GUIDE.md)
for copy/paste submission commands and success dependencies.

The builder stores sources and compiled/prepared files in its build_dir.
Choose a new named path, or leave None to generate one under .stella_builds/.
The separate runtime output_dir is chosen by the run script.
The run script selects the latest completed build (or a specific build_dir)
and stages only runtime files into its new output_dir. Sources, objects,
Eve/opacity executables, and build logs remain in the build cache.

Model paths resolve from the code checkout; run output_dir resolves from the
launch directory. With output_dir="output", launching from run_z37/ writes
run_z37/output/. Multiple fresh run folders may reuse one saved build.

For Slurm clusters, use the matching build_stella.slurm and run_stella.slurm
pair with your site's GNU/MPI environment and account/partition options.

### Dependencies

| Part | Requirement |
| --- | --- |
| Runner | Python 3.8 or newer; standard library only |
| Trefor preprocessor | GCC and Make |
| Fortran build | GNU Fortran 10+ and a compatible MPI Fortran wrapper |
| Opacity generation | Six MPI processes, matching the six compiled epochs |
| Hydrodynamics | One process in this build |
| FLASH-X conversion | Additional Python packages: yt and NumPy; HDF5 support through that environment |
| Plotting examples | NumPy and Matplotlib |

Do not run a long simulation on a login node. Do not launch six copies of the
serial STELLA executable. The six-process allocation is for opacity creation.
The template does not provide GPU acceleration.

### Meaning of this example

- `no_decay=True` makes a deliberately non-radioactive model. Set it to False
  to retain the supplied Ni56 profile and its decay heating.
- `end_days=300` is an **absolute physical model age**, not 300 days added to
  the FLASH snapshot. The snapshot's initial clock is retained.
- `max_steps=10000000` is a step budget, not a promise of reaching day 300.
- There is no default 30-minute cap in this cluster entry point. Your queue's
  wall time and any explicit `max_seconds` still apply.
- The default opacity composition stride is four zones. It is a numerical
  resolution choice to test, not a demonstrated converged value for z37.
- `frequency_groups=40` selects a cheaper frequency grid for a fresh test.
  The default is 100; matching executables and tables are generated
  automatically. Compare its results with the reference grid.

## 3. What happens after the command

```mermaid
flowchart TD
    A[Matching hyd, abn, dat inputs] --> B[Validate and copy to a fresh work directory]
    B --> C[Apply requested Ni, age, output, and step-budget settings]
    C --> D[Set zone dimensions and opacity grid]
    D --> E[Build Trefor, Eve, opacity generator, and STELLA]
    E --> F[Eve: create mod, xni, and rho initial-model files]
    F --> G[Six MPI workers create opacity epochs]
    G --> H[Serial STELLA radiation hydrodynamics]
    H --> I[Periodic binary checkpoints and profiles]
    H --> J[Normal-end photometry and spectrum post-processing]
    J --> K[Products moved to res]
```

All compilation and simulation changes happen in the copied work tree.
Original input files are not rewritten. The source checkout supplies the
code and templates; the work copy is the exact configuration to inspect for
an individual simulation.

The wrapper checks zone counts, finite values, increasing radii, positive
shell mass/density/temperature, abundance sums, and agreement between shell
mass and radius/density geometry. It also requires the foreign Ni-profile
branch (`KNadap < 0`) and unity `expfac`, `velofac`, `rhofac`, and `xnifac`.
These checks detect malformed mappings; they do **not** prove physical
energy conservation or a scientifically suitable handoff epoch.

## 4. Follow a run and recognize completion

Inside the chosen work directory:

```bash
tail -f logs/stella.log
tail -n 5 run/strad/progress.tsv
cat run_status.json
```

The four telemetry columns are accepted step, physical model age in seconds,
accepted timestep in seconds, and proposed next timestep in seconds. The
raw console `Hu` value is in STELLA internal units and must not be read as
seconds. `Utime` is about `1.092e6` seconds for the current constants.

`run_status.json` is written when the hydrodynamic monitor returns. Exit code
0 from the top-level runner means its endpoint check passed; code 2 denotes
an early stop. A Fortran `STOP` can itself return code zero even after a
problem, so inspect the wrapper status and log as well as the shell status.
Build and opacity failures can terminate before a hydrodynamic status exists.

The default guards stop after 100 consecutive accepted steps below `1e-10`
physical seconds, or 600 wall seconds without an accepted step. The optional
wall-time cap is separate. A scheduler signal terminates the monitored solver
and records a reason; it does not force a new checkpoint. Already written
periodic checkpoints remain available.

### Do not confuse three different times

1. **Physical model age:** initialized from the `.hyd` header.
2. **Observer time:** output after light-travel and observer-frame processing.
3. **Wall time:** time spent by the computer.

The supplied z37 `0490` profile starts at `332.246474` physical seconds. A
simulation step of one physical second can cost a fraction of a wall second,
many wall seconds, or more, depending on the model and matrix solve.
The first short diagnostic was not a runtime benchmark for hundreds of days.

## 5. Fresh builds and restart boundaries

build_stella.py establishes the copied model, grid, composition, binary files,
and opacity epochs in an automatic .stella_builds/ workspace. Changing those physics/grid settings
requires a fresh build. run_stella.py reads the completed setup; runtime
settings cannot change its frequency groups or radioactive composition.
A stopping age beyond the prepared opacity coverage requires a new build.

The run script starts the prepared initial model and refuses an existing run
directory. To continue a stopped run, edit SETTINGS in restart_stella.py and
run it on one core. It preserves the source and stages its checkpoint set,
executable, and tables in a new directory. This is a legacy cold restart;
scientific agreement with uninterrupted evolution still needs validation.
See the restart discussion in the troubleshooting chapter for requirements.

## 6. Preparing a recombination study

A useful progression is:

1. Audit a FLASH snapshot and its energy conventions before mapping.
2. Run a short continuation with the desired radioactive treatment.
3. Check physical time, source powers, energy balance, and ionization profiles.
4. Compare spatial and opacity composition resolutions.
5. Compare a smaller multigroup frequency grid against the reference grid.
6. Compare multiple physically suitable handoff epochs.
7. Extend the run toward 100–300 days after those checks.

Turning off radioactivity removes one source. It does not establish that
all escaping luminosity is recombination energy. Stored shock heat,
compression, expansion, shocks, diffusion, gravity, and any imposed source
still matter. Follow the EOS ionization state and energy budget alongside
luminosity and photospheric recession.

The current converter retains inward-moving and bound material outside its
cut. A fixed inner Lagrangian boundary is not an accretion model for fallback
onto a black hole. Treat that as a physical modeling question, not something
to hide by clipping negative velocities.

## 7. What was actually verified

The local work checked the GNU build and a bounded z37 run, the removal of
the artificial Ni56 floor, a short zero-Ni full-pipeline run, and separate
Fortran tests of zero deposition, zero decay heating, retained thermal-bomb
heating, and retained trace-Ni heating. A 300-day setup was compiled with
age coverage and prescribed outputs extended appropriately.

The Slurm and Spock PBS templates were syntax-checked, not submitted on your
cluster. A subsequent 40-group test built fresh executables, generated six
matching opacity epochs, and completed five hydro steps. Its `.ph` file has
69 observer frequency entries, consistent with capacity 70. A full 300-day
light curve, a gray implementation, and 40-versus-100-group scientific
convergence have not been validated by these short tests.

Earlier logs/notes sometimes called the default “96 groups.” That is the
legacy base alias: the compiled transport dimension is **100**. The metadata
writer now records both separately. Historical run artifacts have not been
retroactively changed.

## References and scope of authority

For exact behavior, the source selected by the makefile takes precedence over
generic descriptions of STELLA. The reference chapters link the relevant
files. Useful primary background includes:

- [Blinnikov et al., comparative modeling of SN 1993J](https://arxiv.org/abs/astro-ph/9711055): multigroup radiation hydrodynamics and comparison with another transport code.
- [Paxton et al., MESA and STELLA coupling](https://arxiv.org/abs/1710.08424): an example of a production handoff workflow; not a guarantee that every feature described there exists in this older checkout.
- [Sapir, Katz & Waxman, radiation-mediated breakout](https://arxiv.org/abs/1103.5075): physical breakout criterion and optically trapped shock regime.
- [Morozova et al., SNEC](https://arxiv.org/abs/1505.06746): an example of equilibrium-diffusion light curves and colors obtained with a blackbody assumption, distinct from this build's multigroup calculation.

License terms are in [`LICENSE`](../LICENSE).
