# Physics and numerical methods

[Guide contents](../USER_GUIDE.md)

This is an explanation of the active source path, not a derivation of every
finite-difference coefficient. Equations below are schematic continuum or
diagnostic relations. The implemented staggered discretization, radiation
normalization, viscosity, and boundary terms must be read in the linked source.

## 1. Geometry, state, and hydrodynamics

The model is one-dimensional and spherical. The radial mesh is Lagrangian:
shell masses are fixed during the ordinary evolution, while interface radii
and velocities change. This is not a multidimensional shock/fallback solver.

For shell mass coordinate `m`, the familiar continuum relationships include

\[
\frac{\partial r}{\partial t}=u,
\qquad
\frac{1}{\rho}=4\pi r^2\frac{\partial r}{\partial m},
\]

with momentum evolution from pressure gradients, gravitational acceleration,
radiative force, and the configured artificial-viscosity/smearing terms.
The gas energy equation couples expansion/compression work, radiation exchange,
diffusion/transport losses and gains, and prescribed heating.

The actual imported shell density is reconstructed from the moving interfaces,
not independently advected as another state variable. The inner radius is
fixed by `Rcen`; the central mass supplies gravity. This does not automatically
allow mass to cross the inner boundary and accrete onto a remnant. A bound
envelope can therefore challenge both the physical boundary choice and the
numerics even when every input number is well formed.

The default is ordinary hydrodynamics (`KNadap=-4`), not imposed homology.
The `abs(KNadap)=5` branch enforces homologous behavior and suppresses some
acceleration terms. It is a different calculation, not a harmless speed setting.

Source: [hydrodynamic residuals](../../strad/hcdfnrad.trf),
[initializer](../../strad/begradsepOld.trf),
[main driver](../../strad/stradsep5tt.trf).

## 2. Radiation variables and closure

The outer radiation field is represented in frequency groups by angular
moments commonly denoted `J`, `H`, and `K`. In a conventional normalization,
these are the intensity's angular average, flux moment, and pressure moment;
the code further scales them into its own variables. `K/J` is the Eddington
factor used to close the moment equations.

The radiation equations are time dependent and coupled to gas motion, with
comoving-frame/Doppler and observer-conversion terms appropriate to this
nonrelativistic supernova formulation. Do not apply the build as a general
relativistic radiation solver.

Eddington factors are obtained from a formal transfer solution on rays/
impact parameters using the Feautrier method, then updated/interpolated
according to the driver's rules. This is more informative than assuming a
blackbody spectrum everywhere, but it is not a full non-LTE line-by-line
spectral calculation.

The code identifies `Ncnd` inner zones for equilibrium-diffusion treatment.
Here the name “conductive zones” refers to the optically thick radiation
approximation. It should not be interpreted as a switch for microscopic
electron thermal conduction. The outer `Nzon-Ncnd` zones carry explicit
multigroup radiation variables. `FitTau`, `TauTol`, and `CHNCND` affect the
interface; `Ncnd` can change during a run.

For the three-variable hydro build, the active system size is

\[
N = 3N_{\rm zon} + 2N_{\rm frus}(N_{\rm zon}-N_{\rm cnd}).
\]

`Nfrus` is the currently active frequency count, which need not equal the
compiled maximum `NFREQ=100`. A movement of the diffusion interface or change
in active groups can change matrix cost and integration behavior.

Source: [multigroup Jacobian](../../strad/hcdfjrad.trf),
[transport coupling](../../strad/traneq.trf),
[Eddington closure](../../strad/eddi.trf),
[optically thick bookkeeping](../../strad/nthnew.trf).

## 3. EOS, ionization, and recombination

`URSOS` in [sahaandd.trf](../../src/sahaandd.trf) computes the matter state
and derivatives used by the implicit solve. The active source includes
Saha/LTE ionization, translational gas contributions, ionization-energy
contributions, and electron/degeneracy-related treatment. A `RADP` flag controls
whether the equilibrium radiation contribution is included in a particular
EOS call. The transport region treats radiation separately, so simply adding
`aT^4` to every gas energy call would double-count it.

EOS species are reduced element groups, with `Natom=15`. This is distinct
from the opacity package's atomic arrays and its own ion-stage limits. The
presence of `nlte_param1.inc` or a file named “kinetics” elsewhere does not
make this active build a time-dependent non-LTE ionization solver.

Recombination enters through both thermodynamics and opacity:

- Ionization energy stored in the EOS changes as matter recombines.
- The electron population and atomic opacity change.
- The resulting opacity change can alter diffusion and the location of the
  photosphere/recombination front.

There is no `--recombination` switch that adds an independent fixed luminosity.
A plateau or redward evolution is an emergent result of the coupled model.
To distinguish “recombination controls opacity” from “ionization energy
dominates the radiated energy,” compare the energy budget and ionization
profiles rather than labeling every non-radioactive photon as recombination.

For a weak outflow, stored thermal energy, compression, gravity, additional
shocks, and diffusion can remain important. A 100–300 day run is not
automatically a quantitatively reliable nebular spectrum: LTE, atomic data,
temperature limits, and the absence of a detailed non-LTE spectral calculation
must be assessed.

## 4. Opacity and energy exchange

The active atomic routine is
[opacityInSh.trf](../../vladsf/opacityInSh.trf). It includes electron scattering,
spectral-line expansion opacity, free-free absorption, and bound-free
photoionization, including inner-shell contributions. Atomic populations are
obtained through an LTE/Saha-Boltzmann calculation in that opacity package.
H-minus bound-free absorption is included through the active `hminusBF`
Trefor node. A commented duplicate call beside that node must not be mistaken
for disabling the contribution.

The transport interpolator distinguishes total extinction and true absorption
when `SCAT=T`. With `SCAT=F` it uses total extinction as absorption. This is a
thermalization change, not simply removal of the Thomson cross section.

The Rosseland mean is computed from the multigroup extinction with the
temperature derivative of the Planck function as weight. It is used by
equilibrium-diffusion and related diagnostic calculations. The tables and
interpolation limits are described in [the opacity chapter](OPACITY_TABLES.md).

The precomputed expansion-opacity epochs use `dvdr = 1/t_table`. The main
hydrodynamics need not be homologous, so strongly compressing or nonmonotonic
flows deserve special scrutiny: a single expansion-age opacity parameter is
not a fully local velocity-gradient treatment for every shell.

## 5. Radioactivity and prescribed sources

This branch carries a Ni56 profile separately from the EOS Fe proxy and
stable-Ni group. The decay chain is Ni56 → Co56 → Fe56. In
[`nico.inc`](../../src/nico.inc), the parameters include:

| Symbol | Value | Meaning |
| --- | ---: | --- |
| `tNi` | 8.8 days | Exponential decay timescale, not a half-life |
| `tCo` | 111.3 days | Exponential decay timescale |
| `epsNi` | `3.9656224881e-2` | Source coefficient in the heating routine's `1e12 erg g⁻¹ s⁻¹` units |
| `epsCo` | `7.0232694190e-3` | Co-chain gamma-source coefficient in those units |
| `epspst` | `2.3346047930e-4` | Locally deposited positron-source coefficient |

The foreign-profile heating branch uses combinations of `exp(-tday/tNi)`
and `exp(-tday/tCo)` with the gamma-deposition field and the local Ni profile.
Gamma transport in [gdepos6.trf](../../strad/gdepos6.trf) is a one-group
calculation, separate from the optical/UV multigroup calculation. The active
gamma scattering switch is false; a coefficient `Capgam=0.05` is combined
with electron-fraction information in that implementation. It is not an
optical opacity or a resolved gamma-ray spectrum.

The old Ni56 floor of `1e-6` was removed in this checkout. Default runs retain
the supplied abundance subject to Eve's normal abundance normalization.
`no_decay=True` transfers radioactive Ni56 to the Fe proxy in the work input,
sets the radioactive source to zero, skips gamma transport when total Ni mass
is zero, and skips decay heating. Stable Ni is retained.

The thermal-bomb terms in [VOLEN](../../src/volenpumnoint.trf) remain active
when deliberately configured, even with no Ni. Added kinetic energy is
handled by the initializer. `no_decay=True` is therefore not “all heating off.”
The current [burnc.trf](../../src/burnc.trf) is a return-only stub: this build
is not a new explosive-nucleosynthesis calculation.

**Ni-rich handoff caveat:** the converter does not explicitly preserve an
independently evolved initial Co56 population. The opacity front end evolves
Ni relative to `table_age - model_age`, while the heating expression uses
the model's age variable. Audit the intended abundance reference epoch and
decay history before interpreting a Ni-rich imported snapshot. Preserving a
number in `.xni` alone does not validate the whole radioactive history.

## 6. Artificial viscosity and smearing

Shock-capturing terms appear in the momentum/energy discretization. `AQ`
enters a quadratic pressure term active for compression. The additional
`RTphi` prescription uses `BQ`, `DRT`, `NRT`, radius, shell mass and optical
depth. `Rvis` appears in radiation-flux regularization.

These terms can change shock width and kinetic-to-radiation conversion.
They should not be tuned solely to obtain a desirable luminosity or a larger
timestep. Check convergence, shock structure, and total energy after a change.
They are also not a replacement for resolved multidimensional mixing.

Source: [hydro residuals](../../strad/hcdfnrad.trf),
[radiation residuals](../../strad/hcdfjrad.trf),
[RTphi construction](../../strad/stradsep5tt.trf).

## 7. Implicit integration and timestep control

The standard setup uses the variable-order Gear predictor/corrector through
[stiffbghY12m.trf](../../strad/stiffbghY12m.trf), coefficients from
[cosetbgh.trf](../../strad/cosetbgh.trf), and the
[Y12M sparse solver](../../sparse/y12m.f). Nonlinear corrections, rejected
steps and Jacobian refreshes are normal parts of the integration.

For hydro variables, the error denominator is based on

\[
Y_{\max,i} = \max(|Y_i|,\mathrm{FLOOR}_i)\,W_{\rm acc,i}.
\]

The stepper forms a norm from scaled error estimates and adapts step and/or
order. The implementation uses `EPSJ=EPS*sqrt(N)` in the norm thresholds;
`EPS` should not be read as an identical strict relative bound on every cell.
Radiation error scaling has separate branches involving frequency and noise
floors.

`MAXER` identifies the variable with the largest scaled estimated correction.
For `NVARS=3` and a spatial count `Nz`:

| Index range | Variable |
| --- | --- |
| `1 … Nz` | Radius |
| `Nz+1 … 2Nz` | Velocity |
| `2Nz+1 … 3Nz` | Matter temperature |
| Above `3Nz` | Radiation variables; decode using active `Ncnd` and `Nfrus` |

Negative velocity by itself does not mandate a small step. Rapid changes,
zero crossings, shocks, inaccurate boundaries, cooling, and rejected
nonlinear/error tests can constrain it. Larger steps may become possible
as an ejecta model expands, but there is no monotonic-growth guarantee.

In the bounded z37 diagnostic, the largest-error indices mostly mapped to
inner-zone velocities. That explains the immediate numerical constraint in
that test; it is not a proof of the ultimate physical cause in every run.

### Floors are not all the same thing

| Mechanism | Meaning |
| --- | --- |
| Removed Ni56 floor | Former artificial physical abundance/source; no longer imposed |
| `.dat` `FLOOR` values | Numerical error/noise scales; not direct lower bounds imposed on physical density, velocity or temperature |
| Eve 2000 K preparation floor | A real initial-temperature modification in `evesn2.trf`; matters for cold mapped cells |
| Opacity coordinate clamps | Boundary treatment outside the tabulated density/temperature axes |
| `p_x_i_flo=1e-17` in atomic opacity | A threshold for selected atomic contributions; not a global Ni abundance replacement |
| Log-output floors | Prevent logarithms of zero in diagnostics; a displayed minimum need not be a physical abundance/source |
| Low-temperature `DustK` term | Phenomenological addition in HAPPA below its temperature threshold; not a dust-formation network |

## 8. Fewer frequency groups, gray transport, and color

Fewer multigroup variables can reduce residual/Jacobian and transfer cost per
step. They do not necessarily enlarge the accepted physical timestep. The
active-system-size equation above explains the coupling: when most zones are
in equilibrium diffusion, the relative benefit can differ from a fully
transport-dominated model. Matrix fill and solver behavior make wall-time
scaling nontrivial.

The MESA/STELLA study used 40–200 groups and discussed a faster 40-group
bolometric calculation. That is a useful comparison to test, not a universal
accuracy result for a weak, bound, recombining z37 model.
[Paxton et al.](https://iopscience.iop.org/article/10.3847/1538-4365/aaa5a8)

### A 40-versus-100 group experiment

Set `frequency_groups=40` in build_stella.py SETTINGS and build successfully.
Then choose a fresh output_dir in run_stella.py and run it. The latest
successful build is selected automatically; build_dir can pin a specific one.

The option accepts integer counts from 40 through 200; that wrapper range is
not an accuracy guarantee. Set it to None to retain the template/prepared grid (currently 100).
Preparation sets `@Nfreq=N-4` and `@Mfreq=N+30` only in the copied `zone.inc`,
so 40 actual groups use aliases 36 and 70. It rebuilds all components and
generates matching opacity tables. The source template is unchanged.

Use a separate directory for each comparison. The hydro-only runner reads
the completed build and has no frequency-count setting.
Inspect `setup.json` and the copied include to confirm the grid.

Compare the bolometric light curve, integrated radiated energy, ionization
front, photospheric history, temperatures, and any colors of interest. The
convergence comparison is still required even when a short build/run test
succeeds. Reusing old opacity tables with a different compiled grid is
inconsistent.

### Short local timing comparison

A paired test of the 415-zone input evolved from 332.246474 seconds to the
first accepted step past 400 seconds, using zero Ni, identical hydro controls,
six 1–100 day opacity epochs, coarse composition stride 207, GNU `-O2`, and
one thread. Compilation and table generation were excluded from timing.

| Actual groups | Hydro wall time | Accepted steps | Wall seconds per step |
| --- | ---: | ---: | ---: |
| 100 | 84.03 s | 149 | 0.564 |
| 40 | 26.01 s | 149 | 0.175 |

The measured speedup is about 3.2 for this early segment on this machine.
The final physical ages are 400.725 and 400.254 seconds respectively, so
the endpoints agree to within one accepted step. Sparse matrix costs need
not scale linearly with group count. This single comparison is not a Spock
benchmark, a prediction for hundreds of days, or a luminosity-convergence
test. The composition stride also differs from the production default four.
Raw progress, executable/input/table copies, and `timing.json` are retained
in the local output library under `z37_frequency_timing_20261229/`.

### Gray is not the same as fewer groups

No supported `--gray` switch or validated whole-model gray target was found
in this checkout. `KNadap=-6` freezes table selection; it is **not** gray.
The equilibrium-diffusion interior is also not a global gray transport mode.
Making `NFREQ` very small does not by itself provide the correct gray mean
opacities, closure, surface boundary, frequency-coupling, and output treatment.

A properly implemented gray model can predict a bolometric light curve.
With luminosity and photospheric radius one can impose a blackbody estimate

\[
T_{\rm eff}=\left(\frac{L}{4\pi\sigma R_{\rm ph}^2}\right)^{1/4}.
\]

Cooler blackbodies are generally redder and hotter ones bluer, but a color
estimated this way is an added spectral assumption. It is not a wavelength-
dependent prediction from gray transport. The SNEC paper is an example of
gray/equilibrium-diffusion light curves with blackbody-based broadband estimates.
[Morozova et al.](https://arxiv.org/abs/1505.06746)

For color evolution, use the multigroup SED or consistent broadband indices,
such as `B−V`. Larger `B−V` means redder under the same zero-point convention.
Scattering and line blanketing can separate effective and color temperatures;
neither coarse STELLA groups nor blackbody fits resolve every spectral line.

## 9. Handoff before breakout

Breakout is controlled approximately by optical depth ahead of the shock
approaching `c/v_shock`. If the prior hydrodynamic calculation does not
follow radiative escape, prefer a handoff while radiation is still trapped,
with `tau_ahead >> c/v_shock`, and assess the result's sensitivity to that
choice. There is no universal fixed number of seconds before breakout.
[Sapir, Katz & Waxman](https://arxiv.org/abs/1103.5075)

Measure shock propagation from several suitably separated snapshots; the
shock speed is not simply the largest gas velocity. Include overlying CSM
in the optical-depth integral. A shock can leave the nominal stellar surface
without having broken out of an optically thick CSM.

For the supplied 232- and 332-second z37 snapshots, the outer compression
features remained in nearly the same radial cells over that interval in the
initial inspection. Those two files alone did not establish a reliable shock
speed or certify a pre-breakout handoff. Additional snapshots and a physically
appropriate opacity/energy audit are needed for that scientific conclusion.
