# Outputs and analysis

[Guide contents](../USER_GUIDE.md) · [Source map](REPOSITORY_AND_SOURCE.md)

## 1. Where to look

The copied work directory contains `logs/`, `run/strad/`, `res/`, and setup
metadata. During evolution, inspect `logs/stella.log` and
`run/strad/progress.tsv`. At normal termination the driver runs photometry
and bolometric post-processing and moves several text products into `res/`.
An interrupted calculation can leave them in `run/strad/`, and some final
products may not yet exist. File existence alone does not establish completion;
check `run_status.json` and its final physical age.

The principal writers are [lbalsw.trf](../../strad/lbalsw.trf),
[tt4strad.trf](../../strad/tt4strad.trf), and [lbol.trf](../../strad/lbol.trf).
Always inspect the actual file header: historical plotting utilities in this
repository were written for several different output versions.

## 2. Clocks and units

- `progress.tsv` reports accepted step, physical age in seconds, accepted
  timestep in seconds, and proposed next timestep in seconds.
- Light curves and observer-frame profiles generally use observer days.
  Light-travel processing can shift these relative to the physical model clock.
- The `.hyd` header sets the physical starting age. Keep it in the output time
  axis; do not add that age a second time.
- The existing root plotting script has a historical s15 time offset. Review
  it before applying it to a new z37 run with a correctly initialized clock.

Many profile columns are logarithms or scaled quantities. A label such as
`lgD-6` means `log10(rho / 1e-6 g cm^-3)`, not `log10(rho)`.

## 3. Bolometric luminosity: `.lbol`

The five columns written by the current post-processor are:

| Column | Meaning |
| --- | --- |
| 1 | Observer time, days |
| 2 | `log10 L` integrated over approximately 3250–8900 Å |
| 3 | `log10 L_bol` over the frequency range integrated by this post-processor |
| 4 | `log10 L` shortward of 3250 Å |
| 5 | `log10 L` longward of 8900 Å |

Luminosities are in erg/s before taking the logarithm. The optical integral
is not a sum of filter luminosities. Header abbreviations `325` and `890`
refer to the corresponding wavelength boundaries in nm; the source uses
3250 and 8900 Å. “Bolometric” here is a finite frequency-grid integral, not a
guarantee of capturing radiation outside that grid. Do not multiply these
luminosities by a distance or by `4*pi*d**2`.

A minimal plotting example, after installing NumPy and Matplotlib:

```python
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt

path = Path("/your/work/res/MODEL.lbol")
# Keep numeric records and tolerate text headers/Fortran D exponents.
rows = []
for line in path.read_text().splitlines():
    try:
        values = [float(x.replace("D", "e").replace("d", "e"))
                  for x in line.split()]
    except ValueError:
        continue
    if len(values) == 5:
        rows.append(values)
data = np.asarray(rows)
if not len(data):
    raise ValueError("No five-column luminosity records")
plt.semilogy(data[:, 0], 10.0**data[:, 2])
plt.xlabel("Observer time [day]")
plt.ylabel("Bolometric luminosity [erg/s]")
plt.tight_layout()
plt.savefig("luminosity.png", dpi=180)
```

Integrate luminosity over seconds, not days, to obtain radiated energy in erg.
Sort the time axis and handle repeated records before numerical integration.
Do not interpret the initial transient or an incomplete time interval as the
total emitted energy of the event.

## 4. Broadband quantities: `.tt`

After its preamble, the current table has the following 14 fields:

| Column | Meaning / units |
| --- | --- |
| 1 | Observer time, days |
| 2 | Fitted blackbody temperature `Tbb`, K |
| 3 | Fitted blackbody radius `rbb`, cm |
| 4 | Effective temperature `Teff`, K |
| 5 | Approximate last-scattering radius, cm |
| 6 | Radius at optical depth about 2/3, cm |
| 7 | `Mbol` |
| 8–10 | `MU`, `MB`, `MV` |
| 11–12 | `MI`, `MR` — **I precedes R** |
| 13 | `Mbolavg` |
| 14 | `gdepos`, integrated volume-source power in units of `1e50 erg/s` |

`gdepos` is not the escaping luminosity. The volume source can include an
imposed thermal bomb, so the name need not imply purely gamma deposition.

For the current column layout, `B-V = row[8] - row[9]` in zero-based Python
indexing. Larger B−V means redder in that photometric convention. Inspect
filter definitions and zero points in the photometry source before comparing
with observed AB magnitudes or a different filter system. Blackbody fits
are useful diagnostics, but their temperature is not a replacement for the
frequency-dependent emergent spectrum.

For your question about “red or blue,” follow B−V and the spectral energy
distribution along with luminosity. Fewer transport groups may preserve
bolometric luminosity more accurately than individual colors; test both if
you intend to report both.

## 5. Spectral energy distribution: `.ph`

The default header contains 129 `log10(frequency/Hz)` entries, from the
observer-grid capacity `Mfreq-1`. This is distinct from the **100 transport
groups** in the default build. Each data record begins with observer time,
`NFRUS`, and a photospheric-radius field, followed by logarithmic spectral
luminosities `log10(Lnu / (erg/s/Hz))` on that observer grid.

The radius field is in the internal radius units along this writer path;
the current `UR=1e14 cm`. It is not a flux normalization. Do not treat every
observer entry as an independently evolved transport group; inspect `NFRUS`,
the grid, and any filled edge values. The current bolometric post-processor
integrates only its selected active range, bounded by the transport dimension.

Use `nu*Lnu` versus wavelength to view energy per logarithmic frequency
interval. Convert wavelength using `lambda=c/nu`. Reversing from increasing
frequency to increasing wavelength also reverses the array ordering.
For a quantitative luminosity integral, use `Lnu dnu`, or the corresponding
correctly transformed `Llambda dlambda`.

## 6. Hydrodynamic profiles: `.swd` and `.res`

The current `.swd` records have 13 fields:

| Column | Meaning |
| --- | --- |
| 1 | Observer days; intermediate zone rows can contain zero |
| 2 | Zone index |
| 3 | `log10(exterior mass / Msun)`, including the outer half-zone contribution |
| 4 | `log10(radius / cm)` |
| 5 | Velocity in units of `1e8 cm/s` for the current constants |
| 6 | `log10(matter temperature / K)` |
| 7 | `log10(radiation temperature / K)` with a diagnostic low-temperature floor |
| 8 | `log10(density / (1e-6 g/cm^3))` |
| 9 | `log10(gas pressure / (1e7 dyn/cm^2))` |
| 10 | Logarithmic artificial-viscosity pressure diagnostic |
| 11 | `log10(volume heating per gram / (1e12 erg/g/s))`, with an output log floor |
| 12 | Local luminosity in units of `1e40 erg/s` |
| 13 | Rosseland opacity, cm²/g |

Split profile blocks when the zone index returns to one; do not group only
by the first column because interior rows can have time zero. The exterior
mass coordinate decreases outward and is not the enclosed mass. Some older
Python readers label the pressure scale incorrectly; follow the writer.

The more verbose `.res` includes hydrodynamics, energies, and ionization
diagnostics. Its abbreviated units include `R14`, `V8`, `T5`, `lgD-6`,
`lgP7`, and energies in `1e50 erg`. Some printed mass branches use offsets
relative to the central mass or an outer reference; inspect the writer before
treating `AM/SOL` as an absolute enclosed mass.

`XHI` in the active ionization diagnostic is **neutral hydrogen**
(`Xion(0,1)`). An increasing neutral fraction is useful evidence of
recombination. The `.swd` temperature alone does not measure that fraction.
Track the front in a consistent mass coordinate, allowing for changing
output cadence and the equilibrium-diffusion boundary.

## 7. Eve checks and binary products

Eve's `.rho` file records the initialized model and logarithmic abundances.
Its displayed abundance floor of `-15` is a formatting/logarithm floor:
physical zero Ni can still print as `-15`. The physical radioactive profile
is in `.xni`; inspect that file and the wrapper audit for a zero-Ni check.
The EOS element mixture and separate radioactive Ni profile serve different
purposes and should not be confused.

`.mod`, `.prf`, `.crv`, `.flx`, and `.dep` include binary products used by
initialization, continuation, and post-processing. Their Fortran sequential
records depend on compiler conventions, dimensions, and code version. Preserve
the whole work tree and logs rather than treating one binary file as a
portable standalone restart. [Restart limits](TROUBLESHOOTING_AND_VALIDATION.md#5-restarts-and-scheduler-stops)
explain what the wrapper does and does not automate.

## 8. Scientific checks for a recombination light curve

Compare bolometric luminosity, integrated emitted energy, matter/radiation
temperatures, neutral-hydrogen fraction, opacity, and photospheric recession.
Inspect energy conservation and residual source power. Removing Ni heating
does not isolate recombination energy from stored shock heat, compression,
gravity, or subsequent shocks.

Store the exact original snapshot, converter options, initial age, remnant
cut, abundance mapping, compiler versions, copied `.dat` and includes,
opacity setup, and run status with every published curve. Use a common
physical or observer time convention for comparisons and state which one.
