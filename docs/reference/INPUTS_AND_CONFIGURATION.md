# Inputs, units, and configuration reference

[Guide contents](../USER_GUIDE.md) · [Settings](SETTINGS.md)

This chapter describes the current FLASH-X workflow and active
[`begradsepOld.trf`](../../strad/begradsepOld.trf) initializer. Values in
examples are examples, not physical recommendations for another progenitor.

## 1. Configuration layers and precedence

| Layer | Examples | When applied |
| --- | --- | --- |
| ASCII model | `.hyd`, `.abn` | Before Eve constructs the initial model |
| Run controls | `.dat` | Read by STELLA and later output processing |
| Eve controls | `run/eve/sn2.eve` | Model preparation and optional rescaling |
| Compile-time grid | `src/zoneSample.inc` → work copy `src/zone.inc` | Before compilation |
| Opacity layout | `src/opacitySample.inc` → work copy `src/opacity.inc` | Before compilation/table generation |
| Opacity epochs | `daybegl`, `dayendl` in copied opacity front ends | Before opacity compilation |
| Driver files | `eve.1`, `ronfict.1`, `strad.1` | Choose input/output filenames for each executable |
| Wrapper overrides | `end_days`, `max_steps`, `no_decay=True`, `opacity_skip`, `frequency_groups` | Modify selected files in the work copy |
| Scheduler | wall time, memory, allocation, MPI plugin | Cluster execution environment |

The original files remain unchanged. Inspect **the copied** `.dat`, `.abn`,
`zone.inc`, `opacity.inc`, and `setup.json` to identify a particular run's
effective configuration. The `.1` suffix on driver files is not the same
thing as the `.1` suffix on an opacity epoch file.

## 2. `.hyd`: hydrodynamic initial model

The input uses whitespace-separated, list-directed Fortran numbers. `E` and
`D` exponent notation are accepted by the wrapper. There is one header and
exactly `Nzon` zone records.

### Header: five fields

```text
timeStart   Nzon   mass_cut   Rcen   rhoCen
```

| Field | Units | Meaning |
| --- | --- | --- |
| `timeStart` | s | Physical age of the imported snapshot, with a documented zero point such as explosion/core collapse |
| `Nzon` | integer | Number of retained Lagrangian shells |
| `mass_cut` / `BM1` | solar masses | Central gravitational mass interior to the retained grid, including excised material assigned to the center |
| `Rcen` | cm | Fixed left boundary radius of the retained grid; not automatically the compact remnant's true surface |
| `rhoCen` | g cm⁻³ | Gas density used to reconstruct the first shell; not the neutron-star/black-hole density |

For a straightforward FLASH mapping set `rhoCen = rho[1]`. Eve uses this
header density for the first shell's mass and zone densities for subsequent
shells. If the header density differs, the first reconstructed mass may
differ from the wrapper's geometry check based on the first row's density.

The wrapper requires positive initial age, nonnegative central mass/radius,
positive central density, and 12–1800 zones with this template. The older
Fortran format can describe some zero-age progenitors, but that is outside
the supported FLASH continuation entry point.

### Zone record: eight fields

```text
k   dM   r_right   rho   T   v_right   M_enclosed   dummy
```

| Column | Field | Units / location |
| ---: | --- | --- |
| 1 | `k` | Consecutive shell index, starting at 1 |
| 2 | `dM` | Shell mass in solar masses; the new wrapper validates this against geometry |
| 3 | `r_right` | Outer shell-interface radius, cm |
| 4 | `rho` | Cell-centered/volume-representative density, g cm⁻³ |
| 5 | `T` | Cell-centered matter temperature, K |
| 6 | `v_right` | Velocity at the outer shell interface, cm s⁻¹; negative values are valid inward motion |
| 7 | `M_enclosed` | Cumulative mass including the core, solar masses; useful for mapping audit |
| 8 | `dummy` | Compatibility field, normally zero |

For imported models, Eve reads columns 2, 7, and 8 into dummy variables and
reconstructs masses from radius/density. They are **not** the mass authority
inside the Fortran solver. The wrapper nevertheless requires a valid positive
column-2 shell mass and agreement within `1e-3` relative error:

\[
\Delta M_k=\frac{4\pi}{3}\rho_k
  (r_{k,\mathrm{right}}^3-r_{k,\mathrm{left}}^3).
\]

The first left radius is `Rcen`; later left radii are the previous row's
right radius. The validator uses `1.989e33 g` per solar mass, matching the
conversion scripts. The core solver's `CMS` constant is `1.9884e33 g`.
Small differences in reported solar-mass totals can therefore arise from
constants as well as Eve's outer half-zone convention. Compare physical
grams and the actual reconstructed grid when auditing conservation.

**Additional Eve transformations:** with the supplied settings, the first
velocity is replaced by `v[2] * r[1]/r[2]`; matter temperature has a 2000 K
preparation floor; composition is normalized; the first-shell and outer
half-zone conventions are applied. See
[`evesn2.trf`](../../eve/evesn2.trf). A structurally valid ASCII file is not
a guarantee of an unchanged energy or momentum distribution after Eve.

## 3. `.abn`: abundances

There is no header. Each of the `Nzon` records has 20 fields. Abundances are
**mass fractions**, not logarithms or number fractions.

| Column | Field | Column | Field |
| ---: | --- | ---: | --- |
| 1 | Shell index | 11 | Na |
| 2–4 | Three dummy values, usually zero | 12 | Mg |
| 5 | H | 13 | Al |
| 6 | He | 14 | Si |
| 7 | C | 15 | S |
| 8 | N | 16 | Ar |
| 9 | O | 17 | Ca |
| 10 | Ne | 18 | Fe-peak group |
| 19 | Stable Ni, represented as Ni58 | 20 | Radioactive Ni56 |

The complete ordered schema is:

```text
1:k  2:dummy  3:dummy  4:dummy
5:H  6:He  7:C  8:N  9:O  10:Ne  11:Na  12:Mg  13:Al
14:Si  15:S  16:Ar  17:Ca  18:FePeak  19:Ni58  20:Ni56
```

`FePeak` and stable `Ni58` are reduced species groups, not a full isotope
network. The exact FLASH-to-group reduction is implemented by the conversion
script. It collects listed H through Ca elements, handles Ni56/Ni58
separately, and places other listed species in its residual Fe group.
Review this approximation for a different nucleosynthetic composition.

The wrapper checks every fraction is in `[0,1]` and the sum differs from one
by no more than `5e-4`. Eve converts the element fractions to number-abundance
variables `Y = X/A`, includes Ni56 in its Fe proxy for the EOS, and normalizes
the abundance sum. The separately stored `.xni` profile is divided by the
same normalization sum. This is why rounded ASCII fractions can change by a
tiny relative amount without any artificial floor being introduced.

The former physical Ni56 floor of `1e-6` has been removed. With `no_decay=True`,
the copied column 20 is set to zero and its fraction is added to copied
column 18, preserving the abundance sum and Eve's Fe proxy. Column 19
(stable Ni) is unchanged. The original `.abn` is not edited.

## 4. `.dat`: run controls

### Record structure

The initializer reads a label line followed by a numeric record for each
parameter group. Preserve record order and label/data pairing. It is not a
free-form key/value file. The Python overrides locate specific label prefixes,
so renaming labels such as `NSTMAX`, `AMNI`, or `abs(NSTA)` can also prevent
automatic editing.

Example from the supplied z37 configuration:

```text
EPS   HMIN   HMAX
0.001   1.D-14   5.D+4
METH   JSTART   MAXORD   KNadap
2   0   4   -4
abs(NSTA)>abs(NSTB)=>reads last   TcurA   TcurB
-2000   -1   0.0   30.0
NSTMAX   NDebug   NOUT   IOUT   MBATCH
36000   100000   1000   -10   1000
```

The omitted later groups are still required; use an existing complete `.dat`
as the template rather than running this fragment by itself.

### Integration and run length

| Parameter | Units | Current z37 value | Behavior / caution |
| --- | --- | ---: | --- |
| `EPS` | dimensionless | `0.001` | Scaled local-error target. Not a guarantee of 0.1% physical or per-cell accuracy |
| `HMIN` | s in input | `1e-14` | Minimum permitted step, converted to internal units. Initial step is `1e5 * HMIN` in this path |
| `HMAX` | s in input | `50000` | Maximum step; it does not force the solver to take large steps |
| `METH` | selector | `2` | 1: implicit Adams; 2: Gear; 3: Brayton-family variant. Use the tested Gear path here |
| `JSTART` | control | `0` | Legacy method/order restart control; initialization may reset it; not the physical model clock |
| `MAXORD` | integer | `4` | Highest requested integration order; coefficient tables impose method-dependent limits |
| `KNadap` | signed selector | `-4` | Frequency/opacity/velocity branch and Ni-profile source; see below |
| `NSTA`, `NSTB` | signed step/file controls | `-2000`, `-1` | Combined with `BEGRUN` and checkpoint existence to select fresh versus continuation records; not simple time bounds |
| `TcurA` | days | `0` | Inactive start-time selector for the current hydrodynamic path; does not reset the `.hyd` age |
| `TcurB` | days | `30` | Absolute physical stop age; `end_days` or `end_time_seconds` overrides the copy |
| `NSTMAX` | steps | `36000` | Step budget added to the initial/read step; rounded to batching constraints; reaching it can stop before `TcurB` |
| `NDebug` | step | `100000` | Threshold for expensive Jacobian/debug output; raising `max_steps` moves this threshold beyond the budget |
| `NOUT` | steps | `1000` | Interval for detailed diagnostic printouts |
| `IOUT` | print selector | `-10` | Zone-printing choice passed to profile diagnostics. Do not assume all historical HDF5 features exist in this build |
| `MBATCH` | steps | `1000` | Periodic checkpoint/curve saving interval; capped by `Lcurdm=1000` in the active initializer |

Fresh work directories avoid accidental continuation because neither member
of the `.prf`/`.crv` pair exists. If only one exists, the legacy driver stops.
The wrapper is not a checkpoint-resume manager.

### Sources and explosion controls

| Parameter | Units | Meaning |
| --- | --- | --- |
| `AMNI` | solar masses | Contaminated mass for the uniform radioactive branch; not the total Ni56 mass |
| `XMNI` | solar masses | Uniform-branch Ni56 mass; for `KNadap < 0`, the initializer integrates the imported `.xni` profile and replaces this value |
| `AMHT` | solar masses above the mass cut | Mass receiving prescribed thermal energy |
| `EBurst` | `1e50 erg` | Thermal-bomb energy |
| `tBurst` | s | Thermal-bomb duration |
| `tstart` / `tbeght` | s | Thermal-bomb start parameter; not the initial FLASH-X clock |
| `EKO` / `EKOB` | `1e50 erg` | Added kinetic energy used to construct a triangular velocity profile |
| `AI1`, `AI2`, `AI3` | mass-fraction coordinates | End, peak, and end coordinates of the kinetic-bomb profile |
| `US` | sign | Outward/inward sign for that constructed velocity profile |

For continuation of an already exploded FLASH model, the supplied examples
use zero thermal/kinetic bomb energies. Nonzero values can add an additional
explosion; the wrapper does not decide whether that is physically intended.
Do not specify a nonzero thermal bomb with zero heated mass or zero duration.
`no_decay=True` does not turn off an explicitly configured thermal bomb.

### Transport and accuracy controls

| Parameter | Current z37 value | Meaning in this build |
| --- | ---: | --- |
| `THRMAT` | `1e-30` | Matrix/Jacobian-control threshold in the implicit machinery; not a heating amplitude |
| `CRAP` | `1` | Legacy scaling used in time/velocity/radiation interfaces; many paths explicitly assume 1. Leave at 1 in this workflow |
| `CONV` | `F` | Legacy convection flag. The current `NVARS=3` configuration is the non-convective build; do not enable convection by changing only this flag |
| `EDTM` | `T` | Eddington-factor/history handling flag; not an on/off switch for all radiative transfer |
| `CHNCND` | `T` | Allows movement of the equilibrium-diffusion/transport interface under the optical-depth criteria |
| `Givdtl` | `F` | Detailed diagnostic branch; also affects normal batching conditions. Keep false for the standard path |
| `FLOOR(R)` | `1e-8` | Minimum radius scale in the error denominator, in internal units |
| `FLOOR(V)` | `1e-3` | Minimum velocity error scale, in internal units |
| `FLOOR(T)` | `3e-2` | Minimum temperature error scale, in internal units; not a 3000 K state clip |
| `FLOOR(RADIAT)` | `1e-2` | Radiation error/noise scaling; radiation branches have their own frequency-dependent scaling |
| Extra `FLOOR(UCONV)` value | `1e-4` | Present in the sample record, but the active `NVARS=3` reader reads four floor values; the fifth is not a fifth evolved field |
| `Wacc(R)`, `Wacc(V)`, `Wacc(T)`, `Wacc(RADIAT)` | `1, 1, 0.1, 1` | Hydro error scales are multiplied by `Wacc`; smaller scales tighten the corresponding error weighting. Radiation handling is separate |
| `FitTau` | `15` | Optical-depth scale for the diffusion/transport interface; not the photospheric `2/3` criterion |
| `TauTol` | `1.3` | Interface adjustment tolerance/hysteresis factor |
| `Rvis` | `1` | Artificial diffusion/regularization in radiation-flux equations |
| `AQ` | `2` | Quadratic artificial-viscosity coefficient active for compression |
| `BQ` | `1` | Coefficient in the additional `RTphi` smearing/viscosity term; can affect kinetic-to-radiation conversion |
| `DRT` | `1` | Controls the small velocity-jump scale entering that regularization; not a universal time or opacity parameter |
| `NRT` | `1` | Real-valued exponent used by that smearing prescription |
| `SCAT` | `T` | Retains the distinction between absorption and total extinction. With false, `HAPABS` is set to `HAPPAL`, treating extinction as thermalizing absorption |

Treat viscosity, smearing, scattering and interface changes as model changes
requiring convergence/physics checks. Increasing a floor or loosening `EPS`
just to enlarge `dt` can change the result.

### Prescribed outputs

After the `NTO then DATA TO` label, read one integer count followed by that
many output ages in days. `KOMAX=80` bounds this format. The sample z37 input
has 22 requested ages from 0.01 to 30 days. When a later endpoint is requested,
the wrapper retains early ages and appends late ages to cover the endpoint,
respecting the 80-slot limit. This is separate from `NOUT` and `MBATCH`.

## 5. `KNadap` branches: distinguish sign and magnitude

| Value / magnitude | Source behavior | Status for this runner |
| --- | --- | --- |
| Negative sign | Read foreign `.xni` distribution | Required |
| Positive sign | Construct/use uniform contaminated-Ni branch | Rejected by the FLASH validator |
| `abs=4` | Time-dependent table selection and ordinary hydrodynamic velocities | Standard `-4` path |
| `abs=5` | Tabulated opacity plus forced homologous velocity behavior, including suppressed acceleration terms | A different physical calculation; do not use as a speed switch |
| `abs=6` | Special fixed-table/time-selection regime (`istim=0`) | Not gray transport; not the ordinary evolving table regime |
| `abs=1,2,3` | Historical frequency/opacity branches named in the initializer | Present selectors are not proof that the currently linked `HAPPA` supports them; it accepts 4,5,6 and otherwise stops |

The Python validator checks only the negative sign. It does not validate
every magnitude against the linked opacity implementation. Use `-4` for the
documented workflow.

## 6. Eve controls and driver files

The imported-model path uses `run/eve/sn2.eve`. Its many polytrope/wind/stellar
construction controls are legacy options, not all active for an imported model.
Key controls for this workflow are:

| Item | Effect |
| --- | --- |
| `expfac` | Scales radius and initial age, temperature inversely, density inversely cubed |
| `velofac` | Scales velocities |
| `rhofac` | Scales density and hence reconstructed mass |
| `xnifac` | Scales imported Ni56 before normalization |
| `Kadapt` / `IWOO` | Select model-preparation branches; the supplied imported-model path is the supported template here |
| Initial `H` in `.eve` | Preparation parameter; the main hydrodynamic initializer subsequently sets its own startup step from `HMIN` |

The top-level runner requires all four rescaling factors to be 1. A deliberate
rescaling experiment needs a separately reviewed preparation workflow.

| Driver file | Selects |
| --- | --- |
| `run/eve/eve.1` | Eve parameter file, diagnostic output, binary model, density profile, imported `.hyd`/`.abn`, and `.xni` filenames |
| `run/vladsf/ronfict.1` | Eve model, Ni distribution, opacity diagnostics and opacity output stem |
| `run/strad/strad.1` | Run name, `.res`, initial-model name, Ni name and opacity-table name |

The runner creates these from the matching templates in `run/`. Editing
`strad.1` does not modify the physical data inside an existing binary model.

## 7. Compile-time grid controls

| Symbol | Current template | Meaning |
| --- | ---: | --- |
| `Mzon` | Set from input | Spatial capacity; exact input zone count for the fresh build |
| `NVARS` | `3` | Radius, velocity, matter-temperature hydro variables |
| `@Nfreq` | `96` | Legacy base alias, **not** the actual group count |
| `NFREQ` | `@Nfreq+4 = 100` | Compiled transport frequency dimension |
| `@Mfreq` | `130` | Observer/output frequency capacity; some output paths use `Mfreq-1` frequency entries |
| `@Ntab` | `14` | Temperature/density table dimension; an earlier active assignment of 10 is overridden by the later 14 |
| `@Ns` | `6` | Opacity age dimension and required rank count in this front end |
| `NYDIM` | `(NVARS+2*NFREQ)*Mzon` | Capacity for the coupled state vectors |
| `MAXDER` | `4` | History-array dimension parameter in this build |
| `NZ` | `3000000` | Sparse-matrix capacity control, not a spatial zone count |
| `@Zone` | `1800` | Imported-model preparation capacity used by the wrapper's zone-count limit |
| `Natom` | `15` | EOS element-group count; Ni56 is separately carried in `.xni` |
| `Nstage` | `28` | EOS ionization-stage capacity; opacity routines use their own smaller ion-stage sets |
| `KOMAX` | `80` | Prescribed output schedule capacity |
| `@Npe`, `@Npc` | `15`, `15` | Ray/impact-parameter capacities used by formal transfer/gamma calculations |

Details of frequency convergence experiments are in the
[physics/numerics chapter](PHYSICS_AND_NUMERICS.md). Changing `src/zone.inc`
in the checkout alone is ineffective for this wrapper: preparation derives
the work copy from **`src/zoneSample.inc`** and then sets `Mzon` and any
explicit `frequency_groups` override. The option takes the actual group
count, not the legacy base alias; the observer capacity is adjusted too.

## 8. FLASH-X conversion scripts

Both model directories contain separate hydro and abundance converters:

| Script | Purpose |
| --- | --- |
| [`hyd_flashx_to_stella.py`](../../z37_model/generate_input/hyd_flashx_to_stella.py) | Uncombined hydro profile |
| [`abn_flashx_to_stella.py`](../../z37_model/generate_input/abn_flashx_to_stella.py) | Corresponding uncombined abundance profile |
| [`combined_hyd_flashx_to_stella.py`](../../z37_model/generate_input/combined_hyd_flashx_to_stella.py) | Hydro profile with selected cells merged |
| [`combined_abn_flashx_to_stella.py`](../../z37_model/generate_input/combined_abn_flashx_to_stella.py) | Abundances using the same merging blocks |

The links above point to z37. The analogous scripts under
[`s15_model/generate_input/`](../../s15_model/generate_input/) are separate
copies; do not assume their hard-coded filenames or cuts are identical.
The converters need yt and NumPy, separately from `run_stella.py`.
For the z37 combined pair, use the wrapper from the repository directory:

```bash
python3 z37_model/generate_input/generate_stella_input.py 100 97 2
```

The arguments are velocity cutoff in km/s, number of retained inner cells
to preserve singly, and merge factor for the rest. The example selects the
first cell with `velx > 1e7 cm/s`, preserves the next 97 cells including that
cell, and merges the rest in pairs. A final incomplete group is kept. The
shared `flash_mapping.py` selects snapshot 490 in one place and handles the
cut and grouping for both converters. Paths resolve from the scripts, so
launching from another directory also works. The wrapper writes matching
`z37_2575_0490_v100_k97_c2.hyd` and `.abn` files and copies the existing `.dat`
template to that stem. Repeating the same settings overwrites that set.
See the [converter instructions](../../z37_model/generate_input/README.md).

This procedure does **not** retain only unbound cells:
bound and inward-moving material farther out remains. The core mass is
`sim_eff_mass` plus the mass excised before that first retained cell.

The scripts calculate shell volumes from left/right radii. Merging sums
mass and volume, sets density to mass/volume, and mass-averages temperature,
velocity, and elemental fractions. The output velocity is placed in an
interface-velocity input field even though it was averaged from FLASH cell
velocities. This is a mapping approximation. A mass-averaged temperature
does not in general conserve EOS internal plus ionization energy, and a
mass-averaged velocity does not preserve the original kinetic energy.
Audit those budgets rather than assuming mass conservation implies energy
conservation.

The abundance converter reads fields listed in `SpeciesList.txt`, groups
them into the 16 mass-fraction columns above, and mass-averages over the
identical blocks. Its printed `Ni56 sum` is a sum of fractions, **not** a
Ni mass; use `sum(dM * X_Ni56)` for that quantity. For a different network,
check every species assignment, especially residual Fe-peak material and
the absence of an independent Co56 history.

These scripts depend on the current ordering returned by `all_data()`.
For a different FLASH layout, verify radial ordering, cell adjacency, units,
and complete coverage before mapping; sorting must apply consistently to
every field and species. The runner checks the resulting ASCII geometry
and fractions but does not validate the original FLASH topology or energy
conventions.

Finally, supply a matching `.dat` with the same stem. The converters write
`.hyd/.abn`, not a complete independently reviewed run configuration. Keep
the snapshot's physical time and compare the Eve-initialized model against
FLASH before interpreting the light curve.

The [332-second mapping audit](FLASH_MAPPING_AUDIT.md) quantifies the current
cut, retained inward/bound material, merging effects, and Eve's first-velocity
change. It also distinguishes the uncombined generator's energy cut from the
combined generator's velocity cut.
