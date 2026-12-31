# Audit of the 332-second z37 mapping

[Guide contents](../USER_GUIDE.md) · [Mapping procedure](INPUTS_AND_CONFIGURATION.md#8-flash-x-conversion-scripts)

This records the **29 December 2026, 10 km/s-cutoff** mapping of local FLASH
checkpoint 0490. The converters now accept explicit cutoff/preserve/merge
arguments; see the [current instructions](../../z37_model/generate_input/README.md).
The historical paired generators were:

- [combined_hyd_flashx_to_stella.py](../../z37_model/generate_input/combined_hyd_flashx_to_stella.py)
- [combined_abn_flashx_to_stella.py](../../z37_model/generate_input/combined_abn_flashx_to_stella.py)

Both scripts were executed with only their input/output paths redirected,
writing to a temporary directory. Their generated `.hyd` and `.abn` files
are byte-identical to the supplied `z37_2575_0490_comb02` inputs. Original
inputs and generator sources were not modified. Detailed measurements are
saved in the local output library under `z37_mapping_audit_20261229/audit.json`.

## 1. Inner cut and retained mesh

| Quantity | Measured value |
| --- | ---: |
| Snapshot age | 332.246473865 s, rounded to 332.246474 s in ASCII |
| Original cells | 1664 |
| First retained zero-based index | 932 |
| Retained original cells | 732 |
| Mapped cells | 415 |
| Original effective central mass | 12.5256709 Msun |
| Central mass after excision | 13.8090410 Msun |
| Retained gas mass | 23.1117335 Msun |

The active combined-script cut is the **first** cell with `velx > 1e6 cm/s`
(10 km/s). Every cell from there outward is retained. The commented energy
criterion and the exception message mentioning `tener` do not describe that
active cut. Excised mass is added to the effective central gravitational mass.

This is not an unbound-only ejecta selection. The retained original tail has
371 inward-moving cells; after merging, 184 zones have negative velocity.
Using the converter's diagnostic `v^2/2 + eint + gpot < 0`, 644 original cells
and about 16.5682 Msun of retained gas are bound. That diagnostic depends on
FLASH's internal-energy and potential conventions; it is not a proof of
eventual fallback or a complete radiation/enthalpy escape criterion.

The uncombined `hyd_flashx_to_stella.py` and `abn_flashx_to_stella.py` instead
use the first positive-energy cell. Thus combined versus uncombined scripts
can change the inner cut as well as resolution. Hold the cut fixed when
isolating a zoning-convergence test.

The two combined scripts choose identical cuts and blocks. For this snapshot,
yt returns increasing radii and adjacent shell faces agree to about
`3.7e-16` relative error. The scripts assume that ordering rather than
explicitly sorting or checking adjacency for arbitrary future snapshots.

## 2. Merging and velocity placement

The first 97 retained cells (indices 0–96) are kept individually. Subsequent
cells are merged in pairs, with one final singleton: 98 single-cell blocks
and 317 two-cell blocks give 415 output zones.

For each merged block, density is summed mass divided by summed volume.
Temperature, velocity, and mass fractions are mass-weighted averages. The
outer radius is the last original outer face in the block.

FLASH cell-centered velocity is thereby assigned to STELLA's outer-interface
velocity field, without an explicit center-to-face interpolation. The
converter does not impose homologous expansion, fit `v=r/t`, or clamp
negative velocities. Its radial scalar momentum sum is conserved to
floating-point precision by mass weighting; that scalar sum is not the
global vector momentum of a spherical star.

Using the same cell-based `sum(dm*v^2/2)` diagnostic before and after merging:

| Quantity | Value |
| --- | ---: |
| Before merging | `1.5339595e50 erg` |
| After merging | `1.5311230e50 erg` |
| Difference | approximately **−0.185%** |

This is the expected loss of resolved velocity variance when averaging.
It is not the complete STELLA discrete kinetic-energy budget, which uses
staggered interface velocities and initialization conventions. Total mass
is conserved before ASCII rounding. Mass-weighted temperature does not
ensure conservation of EOS internal plus ionization energy; the converter
does not reconstruct temperature by solving an energy-conservation equation.

## 3. Eve changes the first velocity

The active [Eve initializer](../../eve/evesn2.trf) applies

```text
veloc(1) = veloc(2) * Radius(1) / Radius(2)
```

For this profile that changes the first velocity from about **17.9242 km/s**
to **29.3019 km/s**, an increase of approximately **63.5%**. This imposes
equal `v/r` on the first two interfaces. It does not make the whole model
homologous. The generated Eve `.rho` confirms the changed first velocity.
This local change warrants a controlled inner-boundary sensitivity test;
the audit does not establish that it caused the earlier timestep limit.

The template's `velofac`, `expfac`, and `rhofac` are all one, so no additional
global velocity/radius/density scaling is requested. Eve's 2000 K initial
temperature clip affects zero cells in this particular mapped profile.

## 4. Global velocity and opacity assumptions

With the supplied `KNadap=-4`, the
[hydro initializer](../../strad/begradsepOld.trf) preserves the imported
velocity field after Eve. `abs(KNadap)=5` is a different branch that forces
`v=C*r`; do not select it when intending to preserve a nonhomologous profile.
The supplied kinetic-bomb energy is zero, so no additional triangular
explosion-velocity profile is requested.

The [opacity generator](../../vladsf/ronfitab.trf) separately sets
`dvdr = 1/(table_age_days*86400)` for expansion-opacity calculations.
The runtime interpolates these age-indexed tables, rather than regenerating
line opacity from each cell's full local FLASH velocity gradient. This is an
expansion-opacity approximation even when the hydrodynamic field includes
compression, inward flow, or departures from homology. Assess its effect
for the weak/bound regions relevant to the intended light curve.

## 5. Composition checks and implications

Mapped abundance sums range from about `0.99999999907` to `1.00000000091`.
The supplied Ni56 mass is approximately `2.3330e-16 Msun`; the old Eve floor
has been removed, so that trace value is preserved unless `no_decay=True` is
selected. Other isotopes are reduced to element groups, with residual species
put into an Fe-peak proxy. An independent Co56 history is not retained.

Useful next comparisons are a common-cut finer mesh, a physically motivated
center-to-interface velocity mapping, an inner-boundary treatment test, and
a conservative thermodynamic remap. Compare initialized energies and later
luminosity/front histories. The audit makes no automatic change to these
physical assumptions or to a running cluster job.

## 6. Is 332 seconds early enough for a reported 5800-second breakout?

The reported breakout time places the handoff about 5468 seconds before
breakout. A time gap by itself does not establish adequate trapping: the
relevant comparison is optical depth ahead of the shock versus `c/v_sh`.
See [Waxman & Katz, shock breakout theory](https://arxiv.org/abs/1607.01293).

As an approximate locator, the strong outer velocity drop is near
`9.832e10 cm` in checkpoint 0487 (232 s) and `1.271e11 cm` in checkpoint
0490 (332 s). Differencing those locations gives about `2.88e8 cm/s`, hence
`c/v_sh` about 104. This is a velocity-drop diagnostic, not a precise
radiation-mediated-shock tracking algorithm.

Integrating `0.2*(1+X_H)*rho*dr` outward from the candidate front in the
mapped 332-second profile gives an optical-depth estimate of order `1.4e10`.
That estimate assumes fully ionized electron scattering and is not a measured
STELLA Rosseland optical depth. It strongly suggests a deeply buried shock,
but cannot validate surface opacity or the breakout spectrum. The checkpoint's
`tauu` values at the candidate front are zero, so they provide no independent
optical-depth check. The checkpoint also records `useRadTrans=0`.

STELLA can evolve nonhomologous hydrodynamics before breakout; the
[MESA/STELLA study](https://arxiv.org/abs/1710.08424) explicitly discusses
handoff without requiring homologous expansion. The converter imports
thermodynamic and hydro fields rather than a separate radiation spectrum/flux.
The active STELLA initialization begins with an equilibrium-diffusion region
and uses thermal/formal-transfer initialization for radiation variables as
transport zones are established. Deep trapping makes this more plausible
than a handoff after photons have begun escaping, but EOS/energy consistency
must still be checked.

For this weak model, retain the current calculation as a reference and
compare a later still-trapped FLASH handoff with consistent cut and mapping
choices. Compare initialized energy, shock position/speed, breakout behavior,
and the later recombination light curve. Early handoff does not remove the
first-velocity change, center-to-face approximation, retained bound gas,
fixed inner boundary, or expansion-opacity approximation documented above.
The local measurements are in `prebreakout_check.json` in the audit output
directory. No later FLASH snapshot was available here to perform that
handoff-convergence comparison.

## 7. Literature on slow inner material and candidate cuts

[Goldberg, Bildsten & Paxton (2019), Appendix A and Figure 30](https://arxiv.org/html/1903.09114)
describe cumulative-energy fallback removal followed by an inner velocity cut.
For their tested Type IIP models, 100–500 km/s cuts had little effect on light
curves/photospheric evolution and sometimes reduced required steps by at least
tenfold. They identify slow inner material/reverse-shock interactions as a
source of STELLA boundary artifacts, and warn against deciding fallback solely
from a single cell's velocity or energy.

[Moriya et al. (2019), Section 2.3](https://arxiv.org/pdf/1906.00153)
map a fallback explosion at breakout, choosing a cut at 3e11 cm for numerical
operation and modeling central fallback power separately. That radius is
model-specific: copying it into this 332-second snapshot would excise the
candidate shock at about 1.27e11 cm.

A read-only scan of this snapshot gives the following candidate contiguous
inner cuts. Each starts at the first cell exceeding the threshold and keeps
the entire outer tail. Values are before regrouping and Eve initialization:

| Threshold | Additional excised mass relative to current 10 km/s cut | Effective central mass |
| --- | ---: | ---: |
| 10 km/s | 0 | 13.8090 Msun |
| 100 km/s | 0.0911 Msun | 13.9001 Msun |
| 300 km/s | 0.3106 Msun | 14.1196 Msun |
| 500 km/s | 0.6122 Msun | 14.4213 Msun |

These measurements are saved as velocity_cut_candidates.json in the local
audit output directory; no new hydro/light-curve comparison was run for these
cuts. At this early handoff, currently bound or inward-moving outer material
can still be accelerated by the shock. Removing all such cells would change
the envelope of interest and disrupt the contiguous Lagrangian mesh.

A controlled comparison should vary the inner cut while retaining consistent
central mass/radius, hydro/abundance alignment, mesh resolution, opacity
sampling, frequency count, and radioactive treatment. Compare conserved
budgets, timestep/error locations, shock/breakout evolution, and recombination
luminosity/front history. Prefer later pre-breakout FLASH snapshots, if
available, to assess whether the fallback/inner cut has settled. The Type IIP
velocity-cut result is motivation for a sensitivity test, not an established
safe threshold for this weak z37 model.
