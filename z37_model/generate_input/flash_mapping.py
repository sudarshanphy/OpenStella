"""Shared cut and cell grouping for the hydro and abundance converters."""
from pathlib import Path
import sys

import numpy as np

DIRECTORY = Path(__file__).resolve().parent
SNAPSHOT = 490  # Change the checkpoint number here for both converters.
CHECKPOINT = DIRECTORY.parent / "chk" / (
    f"failed_1dsph_ug_g37_2575_csm_wenoexp1_sphavg_remapped_hdf5_chk_{SNAPSHOT:04d}"
)


def settings(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 3:
        raise SystemExit("Usage: python3 SCRIPT.py VELOCITY_KM_S KEEP_CELLS COMBINE")
    try:
        velocity, keep, combine = float(args[0]), int(args[1]), int(args[2])
    except ValueError:
        raise SystemExit("Velocity must be a number; KEEP_CELLS and COMBINE must be integers.")
    if not np.isfinite(velocity) or velocity < 0 or keep < 0 or combine < 1:
        raise SystemExit("Require finite velocity >= 0, KEEP_CELLS >= 0, COMBINE >= 1.")
    tag = str(int(velocity)) if velocity.is_integer() else repr(velocity)
    tag = tag.replace(".", "p").replace("+", "")
    stem = f"z37_2575_{SNAPSHOT:04d}_v{tag}_k{keep}_c{combine}"
    # STELLA's five filenames must fit its 160-character input record.
    if len(f"{stem} {stem}.res {stem} {stem} {stem}.1") > 160:
        raise SystemExit("Settings make the STELLA model name too long; use shorter numbers.")
    return velocity, keep, combine, stem


def select_start(r, dr, rho, velocity, cutoff_km_s):
    """Retain a contiguous tail starting at the first v > cutoff cell."""
    arrays = (r, dr, rho, velocity)
    if not len(r) or any(a.shape != r.shape or not np.isfinite(a).all() for a in arrays):
        raise ValueError("FLASH mesh fields must be finite, equally sized 1D arrays.")
    if r.ndim != 1 or np.any(dr <= 0) or np.any(rho <= 0) or np.any(np.diff(r) <= 0):
        raise ValueError("FLASH cells must have positive width/density and increasing radius.")
    left, right = r - dr / 2, r + dr / 2
    if np.any(left < 0) or not np.allclose(left[1:], right[:-1], rtol=1e-8, atol=0):
        raise ValueError("FLASH shell faces must be nonnegative and contiguous.")
    matches = np.flatnonzero(velocity > cutoff_km_s * 1e5)
    if not len(matches):
        raise ValueError(f"No FLASH cell has outward velocity > {cutoff_km_s:g} km/s.")
    return int(matches[0])


def make_blocks(count, combine, keep):
    """Keep the first cells singly, then merge consecutive groups, including the tail."""
    if combine < 1 or keep < 0 or keep > count:
        raise ValueError("Require COMBINE >= 1 and 0 <= KEEP_CELLS <= retained cell count.")
    return ([(i, i + 1) for i in range(keep)] +
            [(i, min(i + combine, count)) for i in range(keep, count, combine)])
