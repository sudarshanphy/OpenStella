# Opacity tables, atomic data, and grid behavior

[Guide contents](../USER_GUIDE.md)

This chapter describes `xinsh.exe`, built from
[`ronfpar.trf`](../../vladsf/ronfpar.trf),
[`ronfitab.trf`](../../vladsf/ronfitab.trf), and
[`opacityInSh.trf`](../../vladsf/opacityInSh.trf). Other front ends in the
repository should not be assumed identical.

## 1. What is tabulated

For selected composition samples and opacity ages, the generator evaluates
frequency-dependent atomic extinction over a temperature/density grid.
Electron populations and ion stages enter electron scattering, line opacity,
free-free absorption, and bound-free absorption. The line list is
[`lineatom.dat`](../../vladsf/lineatom.dat); photoionization fits are supplied
in [`yakovlev/`](../../vladsf/yakovlev/).

An expansion age supplies `dvdr=1/t_table`. The table age therefore controls
an opacity approximation as well as the relative Ni/Co/Fe evolution. It is
not just a filename or an output timestamp.

The generator produces epoch files `.1` through `.6`, plus `.ab` for the
absorption array saved at the final epoch. In these files, the array named
`hpbansc1` contains **total extinction**, absorption plus scattering, not
scattering alone. Misreading that name can double-count or misclassify opacity.

## 2. Default dimensions: aliases versus arrays

| Quantity | Current value | Definition |
| --- | ---: | --- |
| Base alias `@Nfreq` | 96 | Legacy alias in `zoneSample.inc` |
| Actual `NFREQ` | 100 | `@Nfreq + 4` |
| `Mfreq` | 130 | Observer/output capacity; `.ph` uses `Mfreq-1 = 129` frequency entries in this path |
| `Ntab` | 14 | Temperature and density dimensions |
| `Ns` | 6 | Opacity epoch count |
| Composition stride `s` | 4 by default | Set by `--opacity-skip` in the new runner |
| Allocated mixture slots `Nm` | `floor(Mzon/s)+1` | Array capacity, not necessarily the count used by all readers |

For 415 zones and stride 4, `Nm=104`. A single `real*4` opacity cube with
100 × 14 × 14 × 104 entries takes 8,153,600 bytes, about 7.78 MiB. The program
keeps several cubes, two-epoch work arrays, all-epoch scattering storage,
matrix arrays and atomic data. This cube size is not a process-memory estimate.
Reducing stride or increasing groups increases memory as well as generation
cost. Six MPI workers can replicate substantial per-process storage.

## 3. Density and temperature axes

Read the expressions in the actual generator, not only a published table
range for a different version. Here `ir` and `itp` run from 1 to 14:

| Axis | Stored coordinate | Nominal coordinate range |
| --- | --- | --- |
| Density | `RhoTab(ir) = ln(10**(-18+ir))` | `1e-17 … 1e-4 g cm⁻³` |
| Temperature | `TpTab(itp) = ln(10**(3.4+0.2*(itp-1)))` | approximately `2511.9 … 1e6 K` |

These are **natural-log coordinates**, not log10 values in the binary table.
The source uses log10 only to define the uniformly spaced physical grid.

The first and last nodes are fictitious boundary nodes. For density, the
first node is evaluated at ten times its coordinate density, and the last
at one tenth. For temperature, the first node is evaluated at the second
temperature and the last at the penultimate temperature. Thus the true
atomic evaluations at the edges are repeated at interior values:

- Density evaluation range: `1e-16 … 1e-5 g cm⁻³`.
- Temperature evaluation range: about `3981 … 630957 K`.

This is boundary padding, not new low/high-temperature atomic calculations.
The behavior matters for cool recombined gas, hot inner shells, and dense
mapped material. Changing table limits requires reviewing the generator,
atomic coverage, dimensions, interpolation, and convergence together.

## 4. Frequency grid

The opacity front end sets `wlmax=50000 Å`, `wlmin=1 Å`. It creates logarithmic
frequency boundaries from `c/wlmax` to `c/wlmin`, geometric-mean group centers,
and frequency integration weights. This is 100 groups in the default build.

These quantities are stored in physical frequency/wavelength units by the
generator. The hydrodynamic initializer converts frequency values to STELLA
units. Arbitrarily editing wavelength limits in one post-processing routine
without changing the generation and runtime grids is inconsistent.

The observer grid can extend beyond the transport grid and has a different
capacity. Inspect `NFREQ`, `NFRUS`, `Mfreq`, the `.ph` header and actual data
columns separately; they are not interchangeable group counts.

## 5. Table ages and the initialization-time dependency

For epoch index `j=1…6`, the source constructs

\[
t_j=10^{b+(e-b)(j-1)/5}\quad\text{days},
\]

where `b=daybegl` and `e=dayendl` are logarithmic age endpoints. The old
defaults `b=0`, `e=2` mean 1–100 days. Each MPI rank handles one epoch;
the current front end must be run with six ranks.

Before evolving Ni/Co/Fe for a table, it computes

```text
dt = table_age - initial_Eve_model_age
```

and stops if `dt < 0`. A snapshot at five days is therefore incompatible
with an attempted first table at one day. Changing the model's true clock
to zero does not solve the physical consistency problem.

The top-level runner derives:

```text
first_day = max(1, FLASH_age_in_days * (1 + 1e-8))
last_day  = max(100, requested_end_in_days, 1.01 * first_day)
```

It writes the logarithms as double-precision Fortran literals in the copied
`ronfitab.trf` and `ronfndec.trf`. The small margin avoids a negative difference
from floating-point rounding when starting at the snapshot age. A 300-day
calculation therefore receives epochs covering at least day 300. The age
grid is still only six points; its adequacy is a convergence question.

### How the transport chooses epochs

The active initializer and main loop compute a log age and select `istim`:

- Inside the ordinary epoch range, they interpolate between neighboring ages.
- In a special early-age regime and beyond the last epoch, `istim=0` uses
  the final, small-velocity-gradient table rather than unrestricted time
  extrapolation.
- `abs(KNadap)=6` also forces this fixed-table regime.

Near the first epoch there is a special transition branch, not a simple
global interpolation from age zero. Source comments and code in
[`begradsepOld.trf`](../../strad/begradsepOld.trf) and
[`stradsep5tt.trf`](../../strad/stradsep5tt.trf) define the exact branches.
The initializer even contains a legacy `8.6e4` divisor where the stepping
loop uses `8.64e4`; do not assume every old time expression is identical.

## 6. Composition sampling and a legacy tail detail

The generator samples zones `1, 1+s, 1+2s, … <= Nzon`. It does not compute
a new arbitrary mixture from every cell's current thermodynamic state. The
hydrodynamic interpolation uses a selected composition sample rather than
continuous interpolation across all species fractions.

There is an important source-specific boundary detail:

- Generation can produce `ceil(Nzon/s)` composition samples.
- The active readers loop through `floor(Nzon/s)` mixture slots.
- `HAPPA` chooses `im=(kmhap-1)/s+1`, capped at `floor(Mzon/s)`.

For a non-divisible zone count, the final generated sample can therefore be
unused by this transport path. For 415 zones at stride 4, generation samples
through zone 413, but the runtime cap is mixture 103, the sample at zone 409.
For stride 207, generation samples zones 1, 208 and 415, while the runtime cap
is mixture 2. Earlier descriptions of “three mixtures” referred to generated
tables, not three independently selected mixtures in the active transport.

This guide documents that behavior; it does not silently change the indexing
algorithm. Assess its impact near composition boundaries and the outer tail.
Stride 1 avoids this particular non-divisible-tail issue, at greater cost.
Do not change only the reader bound without auditing initialization of all
slots and testing the whole table/read/interpolation path.

## 7. Binary file layout and opacity normalization

The files use Fortran sequential-unformatted records, not text or portable
HDF5. Record markers, integer sizes, endianness, precision and array order
must agree with the producing build.

| File | Record payload in this front end |
| --- | --- |
| `model.j`, `j=1…6` | Epoch index `nw`, age `Stime` in days, `Nfreq`, `Msta`, `Nrho`, `NTp`, wavelength array, frequency boundaries, frequency centers, `TpTab`, `RhoTab`, and the full `hpbansc1` total-extinction array |
| `model.ab` | Full `hpbanab1` absorption array saved by the final-epoch worker |

The arrays have Fortran order, with the frequency index varying fastest.
Opacity cubes are `real*4` in the include; coordinates/physical arrays follow
their declarations and implicit precision in the source. A header is not a
complete format specification without those dimensions and types.

The stored opacity values are natural logarithms of scaled quantities:

\[
q_{\rm abs}=\ln(\kappa_{\rm abs}U_RU_\rho),\qquad
q_{\rm tot}=\ln[(\kappa_{\rm abs}+\kappa_{\rm scat})U_RU_\rho].
\]

The atomic routine accumulates interaction coefficients per length; the
front end divides by density and applies `UR*Urho` to form the stored values.
`HAPPA` exponentiates after interpolation. To interpret its scaled opacity
as cm² g⁻¹, divide by `UR*Urho`, currently `1e8` in the default units.

The absorption table is saved at the final epoch as the approximation used
by this path; there are not six independent `.ab` files in the standard output.

## 8. Runtime interpolation and limits

[`HAPPA`](../../src/hapsepnc.trf) clamps `ln(rho)` and `ln(T)` to the table
coordinate bounds, interpolates log opacity in density and temperature,
and, where active, in log time. It then exponentiates to obtain the scaled
absorption and total extinction. Outside the axes it is not a freely
extrapolated new atomic-physics solution.

`SCAT=T` keeps absorption separate. With `SCAT=F`, the absorption value used
by transport is set to total extinction. A small low-temperature `DustK`
addition exists below `TpDust=0.012` internal temperature (1200 K for the
current units). This is phenomenological; the code does not evolve dust
nucleation or molecules through that term.

The Rosseland opacity in [`oparon.trf`](../../src/oparon.trf) is computed
from the multigroup extinction with Planck-derivative weights, including
finite-difference derivatives used by the solver. A Rosseland mean is not
the same as a spectrum, a true-absorption mean, or the gamma-ray opacity.

## 9. Atomic caches and consistency

`linedata.dump` is a binary cache made from the supplied line data. The opacity
front end uses it when present. Do not carry a stale cache into an experiment
with different line data or an incompatible build and assume it will be
reinterpreted correctly. Fresh isolated work trees are the standard route.

Recompute tables after changing composition, Ni treatment, zone layout,
composition stride, group number/wavelength range, atomic physics, or epoch
grid. Do not combine tables from one run with a model and executable from
another just because their filenames have the same stem.
