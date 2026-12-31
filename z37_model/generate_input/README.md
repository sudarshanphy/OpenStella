# Generate a matched STELLA input set

From the OpenStella repository directory:

```bash
python3 z37_model/generate_input/generate_stella_input.py 100 97 2
```

Arguments, in order:

1. **100**: inner velocity cutoff in km/s. Begin at the first FLASH cell with
   outward velocity strictly greater than this value; keep all cells outside it.
2. **97**: number of retained inner FLASH cells to leave individually resolved.
3. **2**: merge the remaining cells in consecutive groups of two. Use 1 for no
   merging or 3 for groups of three. Keep any final incomplete group.

Both converters use the same cutoff and blocks from `flash_mapping.py`.
This file also selects checkpoint 490 in one place (`SNAPSHOT`). Input paths
are relative to the script directory, so launching from another directory works.
Python needs `yt` and `numpy`; this is separate from building/running STELLA.

The example creates these files beside the scripts:

```text
z37_2575_0490_v100_k97_c2.hyd
z37_2575_0490_v100_k97_c2.abn
z37_2575_0490_v100_k97_c2.dat
```

Names include the cutoff, preserved count and merge factor. Repeating the same
settings overwrites that set. The wrapper copies the existing
`z37_2575_0490_comb02.dat` control template unchanged; it does not initialize
STELLA or generate opacity tables. When changing snapshots, provide the matching
`z37_2575_NNNN_comb02.dat` template too.

Then set `model_file` in `build_stella.py` to:

```python
"model_file": "z37_model/generate_input/z37_2575_0490_v100_k97_c2.hyd",
```

Run `build_stella.py` and `run_stella.py` as usual. The builder sets the planned
endpoint and optional no-decay composition in its own input copy.

The separate hydro and abundance scripts accept the same three arguments if
needed, but the wrapper avoids accidentally choosing different settings.

The mapping keeps the FLASH physical time, sums shell mass/volume, mass-weights
temperature, velocity and abundances, and adds excised inner mass to the central
mass. It does not clamp outer negative velocities or impose `v=r/t`.
As before, averaging velocity loses unresolved kinetic energy, and averaging
temperature does not enforce EOS internal-energy conservation.
