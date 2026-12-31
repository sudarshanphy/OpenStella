# Repository organization and source map

[Guide contents](../USER_GUIDE.md)

## 1. Top-level inventory

| Location | Contents and role | Used by the new runner? |
| --- | --- | --- |
| [`build_stella.py`](../../build_stella.py) | Short build-settings entry point: prepare, compile, Eve, opacity generation | Yes |
| [`run_stella.py`](../../run_stella.py) | Short runtime-settings entry point: load completed build and evolve hydro only | Yes |
| [`tools/stella_workflow.py`](../../tools/stella_workflow.py) | Shared validation, task orchestration, readiness and endpoint checks | Yes |
| [`tools/run_stella_local.py`](../../tools/run_stella_local.py) | Shared preparation, compilation, input edits, opacity execution, telemetry and watchdog implementation | Yes; must be committed with the entry point |
| [`cluster/`](../../cluster/) | Slurm template and Spock PBS template; review site modules/resources | Optional submission routes |
| [`modmake/`](../../modmake/) | Conventional location of ASCII hydro/abundance inputs; contains the bundled toy input | Copied; selected FLASH inputs are installed here in the work copy |
| [`eve/`](../../eve/) | Initial-model preparation source; also an older `eve/run/` template layout | `evesn2.trf` is compiled |
| [`src/`](../../src/) | Shared includes, EOS, opacity interpolation, physical constants, I/O, heating and utility sources | Yes |
| [`src/stl/`](../../src/stl/) | Modern Fortran support modules, constants, configuration and atomic cross sections | Selected modules used during opacity build |
| [`src/util/`](../../src/util/) | Fortran utility modules, including string tools | Yes, through makefile search paths |
| [`src/cp2k/`](../../src/cp2k/) | Legacy support code imported/adapted from CP2K, including a kinds source | Present in the main makefile's search paths |
| [`strad/`](../../strad/) | Main radiation-hydrodynamic sources, closure, solver, gamma deposition, and output synthesis; includes another legacy `strad/run/` layout | Yes, selected files listed below |
| [`vladsf/`](../../vladsf/) | Expansion-opacity front ends and atomic calculations; `lineatom.dat` and photoionization fits | Yes |
| [`vladsf/yakovlev/`](../../vladsf/yakovlev/) | Photoionization fit/data files | Yes |
| [`sparse/`](../../sparse/) | Y12M sparse linear solver and timing source | `y12m.f` is linked into STELLA |
| [`trefor/`](../../trefor/) | C source for the Trefor preprocessor and its configuration templates | Built locally in each fresh work tree |
| [`obj/`](../../obj/) | GNU/other historical makefiles; object/module build location in the copied tree | Yes |
| [`run/eve/`](../../run/eve/) | Templates and runtime directory for Eve | Active runner layout |
| [`run/vladsf/`](../../run/vladsf/) | Opacity runtime directory, control-file template and fit-data copy | Active runner layout |
| [`run/strad/`](../../run/strad/) | STELLA runtime templates and `.dat` examples | Active runner layout |
| [`s15_model/`](../../s15_model/) | s15 FLASH checkpoints, conversion scripts, and converted input variants | Data/examples; not a different solver |
| [`z37_model/`](../../z37_model/) | z37 FLASH checkpoints, conversion scripts, and converted input variants | Data/examples |
| [`python/`](../../python/) | Older analysis/readers, Sphinx notes, and run-environment utilities | Not required by the runner; check Python-3 and format compatibility before use |
| [`tests/`](../../tests/) | Wrapper regressions and a Fortran radioactivity test driver | Verification, not simulation input |
| [`snec_workflow/`](../../snec_workflow/) | Separate SNEC preparation/analysis work in this workspace | Not part of the STELLA execution path |
| `stella_runs/` | Default generated run copies, logs, tables and products | Created on demand; ignored by Git |
| [`README`](../../README), [`readme.stella`](../../readme.stella) | Original instructions and historical developer notes | Background; verify against active sources |
| [`CLUSTER_RUN_GUIDE.md`](../../CLUSTER_RUN_GUIDE.md), [`LOCAL_RUN_GUIDE.md`](../../LOCAL_RUN_GUIDE.md) | Short operations guide and historical local audit | Companion material |
| `argmodelGF*.sh`, `runCode.sh`, `submit_job.sh`, `copy_inputs.sh` | Original interactive/build/run helpers and site-specific examples | Alternative historical workflow, not invoked by `run_stella.py` |
| `killCode.sh` | Legacy process-killing helper | Inspect before using; it is not the Python monitor's scoped cancellation path |
| `plot_bol_luminosity.py` | Local plotting script with a hard-coded historical time offset | Not a general plotting default |

Do not confuse `run/eve/` with `eve/run/`, or `run/strad/` with `strad/run/`.
The new runner executes in **`work/run/...`**. Editing a duplicate historical
template in the other layout may have no effect.

## 2. Build cache and lean run folders

```text
.stella_builds/model_groups_timestamp/
├── setup.json                 # source/input hashes, grid, epochs, build settings
├── input_audit.json           # top-level runner's input audit
├── build_settings.json        # effective preparation settings
├── build_complete.json        # model/tables are ready for hydro
├── logs/
│   ├── trefor-build.log
│   ├── stella-build.log
│   ├── opacity-build.log
│   ├── eve.log
│   └── opacity.log
├── src/, eve/, strad/, vladsf/, sparse/, trefor/   # copied sources and data
├── obj/                       # .o, .mod, include links, local .trfrc
├── modmake/model.hyd, model.abn
├── run/
│   ├── eve/                   # eve2.exe, eve.1, model.mod, model.xni, model.rho
│   ├── vladsf/                # xinsh.exe, ronfict.1, model.1 ... model.6, model.ab
│   └── strad/                 # xstella6y12m.exe, strad.1, model.dat
└── res/                       # empty during build; results go to the run folder
```

The source/object tree above stays in the build cache. The runner stages only
setup.json, build_complete.json, optional provenance, src/zone.inc,
run/eve/model.mod and .xni, the seven model opacity files, and
run/strad/{executable,strad.1,model.dat} into your chosen output folder.
It creates logs/ and res/ there, then writes run_settings.json and results.
A run folder contains no source tree or compiler object/module files.

The compiler's `obj/*.mod` files are **Fortran module interfaces**.
`run/eve/model.mod` is a **binary stellar initial model**. They share a suffix
but are unrelated file formats.

## 3. The active executable selection

[`obj/Stellaf90.mak`](../../obj/Stellaf90.mak) selects the
`stella6y12m` target. That target uses `FILES_TNR6Y12Mold`, including
`begradsepOld.trf`. The nearby `stella6new` target selects `begradsep.trf`
instead. Similar filenames do not mean both routines are active in one run.

The opacity target is `inner` in
[`obj/rparlnx.mak`](../../obj/rparlnx.mak), producing `xinsh.exe` from the
MPI front end, `ronfitab.trf`, and `opacityInSh.trf`. The serial
`ronfndec.trf`/`opacityt.trf` path is present but is not the runner's opacity
executable.

`src/stl/stella_config.f90` contains additional module constants and options.
Do not assume its `p_Mzon` or `p_Nfreq` sets the legacy solver's dimensions:
the active Trefor sources use `src/zone.inc`. Changing an unused configuration
constant does not configure every code path.

## 4. Routine responsibilities

| Source | Main responsibility |
| --- | --- |
| [`eve/evesn2.trf`](../../eve/evesn2.trf) | Reads the imported model, reconstructs masses, normalizes composition, initializes units and time, writes `.mod` and `.xni` |
| [`src/stradio.trf`](../../src/stradio.trf) | Binary model, curve, flux and deposition record I/O; restart-related records |
| [`vladsf/ronfpar.trf`](../../vladsf/ronfpar.trf) | MPI initialization and rank dispatch |
| [`vladsf/ronfitab.trf`](../../vladsf/ronfitab.trf) | One opacity age per rank; frequency grid, mixture samples, density/temperature loops, binary table writing |
| [`vladsf/opacityInSh.trf`](../../vladsf/opacityInSh.trf) | Frequency-dependent atomic opacity calculation, including inner-shell photoionization |
| [`vladsf/lineexpab_cor.trf`](../../vladsf/lineexpab_cor.trf) | Spectral-line expansion-opacity machinery |
| [`src/hapsepnc.trf`](../../src/hapsepnc.trf) | Reads prepared arrays through COMMON blocks and interpolates opacity in density, temperature and age |
| [`src/oparon.trf`](../../src/oparon.trf) | Rosseland mean from multigroup extinction and its numerical derivatives |
| [`src/sahaandd.trf`](../../src/sahaandd.trf) | LTE/Saha EOS, ionization-energy contribution, thermodynamic derivatives and related corrections |
| [`strad/stradsep5tt.trf`](../../strad/stradsep5tt.trf) | Main program, initialization, diffusion/transport region management, accepted-step loop, output and post-processing calls |
| [`strad/begradsepOld.trf`](../../strad/begradsepOld.trf) | Active initializer: reads `.dat`, model and tables, initializes radiation/time variables |
| [`strad/hcdfnrad.trf`](../../strad/hcdfnrad.trf) | Hydrodynamic and equilibrium-diffusion residuals and Jacobian contributions; calls EOS, opacity and heating |
| [`strad/hcdfjrad.trf`](../../strad/hcdfjrad.trf) | Multigroup radiation residuals and Jacobian contributions |
| [`strad/traneq.trf`](../../strad/traneq.trf) | Radiation transport coupling terms |
| [`strad/eddi.trf`](../../strad/eddi.trf) | Feautrier/formal transfer calculation used for variable Eddington closure |
| [`strad/nthnew.trf`](../../strad/nthnew.trf) | Frequency-dependent optically thick-region bookkeeping |
| [`strad/stiffbghY12m.trf`](../../strad/stiffbghY12m.trf) | Implicit predictor/corrector, error tests, timestep/order selection, sparse solve coordination |
| [`strad/cosetbgh.trf`](../../strad/cosetbgh.trf) | Method/order coefficients for the stepper |
| [`sparse/y12m.f`](../../sparse/y12m.f) | Sparse matrix factorization/solution |
| [`strad/gdepos6.trf`](../../strad/gdepos6.trf) | One-group gamma-ray deposition; zero-source early return in this checkout |
| [`src/volenpumnoint.trf`](../../src/volenpumnoint.trf) | Decay and prescribed thermal source power, including the zero-Ni branch |
| [`strad/lbalsw.trf`](../../strad/lbalsw.trf) | Energy/source/surface-loss accounting, EOS/opacity diagnostics, profiles and curve buffers |
| [`strad/tt4strad.trf`](../../strad/tt4strad.trf) | End-of-run spectrum, blackbody-fit and photometric output processing |
| [`strad/begtt.trf`](../../strad/begtt.trf) | Initializer used by post-processing; not the main hydrodynamic BEGIN routine |
| [`strad/lbol.trf`](../../strad/lbol.trf) | Integrates output spectra into `.lbol` bands |
| [`src/burnc.trf`](../../src/burnc.trf) | In this checkout, a return-only stub; not an active explosive nucleosynthesis network |

## 5. Call flow during one accepted step

```mermaid
flowchart TD
    Main[STELLA main program] --> Begin[BEGIN: read dat, initial model and opacities]
    Main --> Loop[Select current opacity epoch and numerical scales]
    Loop --> Step[VTSTIF: predict and correct]
    Step --> Diff[DIFMAT and coupled Jacobian assembly]
    Diff --> Hydro[Hydrodynamics and equilibrium diffusion]
    Diff --> Rad[Multigroup radiation equations]
    Hydro --> EOS[URSOS: EOS and derivatives]
    Hydro --> Opacity[HAPPA / OPACIT]
    Hydro --> Heat[VOLEN: source power]
    Step --> Sparse[Y12M sparse solve]
    Sparse --> Error[Scaled local-error and convergence tests]
    Error -->|retry| Step
    Error -->|accept| Diagnostics[State update, energy diagnostics and outputs]
    Diagnostics --> Closure[Refresh Eddington / gamma closure when required]
    Closure --> Loop
```

This is a responsibility diagram, not a claim that every routine is called
exactly once per step. Nonlinear correctors, rejected steps, Jacobian reuse,
and closure refreshes change the call counts.

## 6. Trefor and editing rules

The maintained solver sources are primarily `.trf`, not the generated `.f`.
Trefor expands includes, aliases and named program nodes into fixed-form
Fortran. Examples of its syntax are `_Include`, `_Do`, `_If`, `_Define`,
`<*node: description *>`, and `%node:`. `--` begins a Trefor comment.

Edit the `.trf` or `.inc` source, then regenerate and rebuild. An edit to a
generated `.f` can disappear at the next build. Trefor alias whitespace and
termination syntax matter; use nearby working declarations as templates.

The runner normalizes the supplied `trfrc.castor` into a build-local `.trfrc`,
links include files in `obj/`, and builds with GNU legacy compatibility.
The original makefiles contain `.IGNORE`; a zero `make` status alone is not
proof that every compilation succeeded. The wrapper also checks logs and
expected executables.

| If changing… | Rebuild or regenerate… |
| --- | --- |
| `.hyd` state, age, core or mesh | Eve; assess new opacities; rebuild dimensions when zone count changes |
| `.abn`, Ni option, composition stride | Eve and opacity tables; consistent solver build |
| `zone.inc`, frequency or table dimensions | All dependent objects, initial model and tables; safest route is a fresh work tree |
| Opacity atomic physics, wavelength range or age grid | Opacity executable and all tables; consistent transport/post-processing grid |
| Solver residuals or heating source | STELLA executable; fresh/revalidated initial and opacity configuration as appropriate |
| Endpoint or step budget within prepared age range | Copied `.dat`; no opacity rebuild solely for a shorter endpoint |
| Endpoint beyond prepared opacity ages | New preparation and tables |

For portability, compile on the cluster and regenerate binary initial models
and tables there. Do not assume Fortran sequential-unformatted files are
portable across compilers, record-marker settings, endianness, and grid sizes.
