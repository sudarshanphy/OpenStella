#!/usr/bin/env python3
"""Plot STELLA's saved photospheric temperature and bolometric luminosity.

Only .crv files are needed, including copies taken during a running calculation.
src/stradio.trf writes one Fortran record containing int32 Lsaved followed by
Lsaved rows of eight real32 values (src/abo.inc). strad/lbalsw.trf saves observer
days, Teff/1000, Rph, Vph, Mbol, MU, MB, MV. We invert its exact magnitude
convention: L = 3.86e33 * 10**((4.75 - Mbol)/2.5) erg/s.

This recovers the luminosity underlying .tt Mbol, including the solver's
3.86e31 erg/s floor. It is not the separate .ph -> .lbol spectral integral.
Temperature is the diagnostic STELLA writes as Teff, not fitted Tbb. Times
already include STELLA's observer-time correction; no time offset is added.
"""
import argparse
from pathlib import Path
import struct
import warnings

import numpy as np


def read_crv(path):
    """Read GNU 4-byte-record-marker .crv files, in either byte order.

    Use complete records only if a live copy ends in an unfinished record.
    Reject inconsistent record markers or dimensions rather than guessing.
    """
    path = Path(path)
    chunks = []
    with path.open("rb") as stream:
        size = path.stat().st_size
        endian = None
        while stream.tell() < size:
            offset = stream.tell()
            marker = stream.read(min(4, size - offset))
            if len(marker) != 4:
                warnings.warn(f"{path}: ignoring incomplete final record at byte {offset}")
                break
            if endian is None:
                candidates = [order for order in ("<", ">")
                              if 4 <= struct.unpack(order + "i", marker)[0] <= 32004
                              and (struct.unpack(order + "i", marker)[0] - 4) % 32 == 0]
                if len(candidates) != 1:
                    raise ValueError(f"{path}: unsupported .crv record layout at byte {offset}")
                endian = candidates[0]
            length = struct.unpack(endian + "i", marker)[0]
            if length < 4 or length > 32004 or (length - 4) % 32:
                raise ValueError(f"{path}: invalid record length at byte {offset}: {length}")
            if length + 4 > size - stream.tell():
                warnings.warn(f"{path}: ignoring incomplete final record at byte {offset}")
                break
            payload = stream.read(length)
            footer = stream.read(4)
            if len(payload) != length or len(footer) != 4:
                warnings.warn(f"{path}: ignoring incomplete final record at byte {offset}")
                break
            if footer != marker:
                raise ValueError(f"{path}: mismatched record markers at byte {offset}")
            count = struct.unpack_from(endian + "i", payload)[0]
            if not 0 <= count <= 1000 or length != 4 + 32 * count:
                raise ValueError(f"{path}: invalid saved-point count at byte {offset}: {count}")
            if count:
                chunks.append(np.frombuffer(payload, dtype=endian + "f4", offset=4)
                              .reshape(count, 8).astype(float))
    if not chunks:
        raise ValueError(f"{path}: no complete saved curve points yet; copy again later")
    return np.concatenate(chunks)


def curve_quantities(data):
    """Return observer days, STELLA photospheric temperature [K], L [erg/s]."""
    with np.errstate(over="ignore", invalid="ignore"):
        luminosity = 3.86e33 * 10.0 ** ((4.75 - data[:, 4]) / 2.5)
    return data[:, 0], 1000.0 * data[:, 1], luminosity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="One .crv file per run")
    parser.add_argument("--labels", nargs="+", help="One legend label per file")
    parser.add_argument("--output", type=Path, default=Path("stella_curve_plots"))
    args = parser.parse_args()
    if args.labels and len(args.labels) != len(args.files):
        parser.error("--labels needs exactly one label per .crv file")
    labels = args.labels or [path.stem for path in args.files]
    try:
        curves = [(path, curve_quantities(read_crv(path))) for path in args.files]
    except (OSError, ValueError) as error:
        parser.error(str(error))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    args.output.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(8, 7), sharex=True, layout="constrained")
    for index, ((path, (time, temperature, luminosity)), label) in enumerate(zip(curves, labels), 1):
        valid_time = np.isfinite(time)
        lum = np.where(valid_time & np.isfinite(luminosity) & (luminosity > 0), luminosity, np.nan)
        temp = np.where(valid_time & np.isfinite(temperature) & (temperature > 0), temperature, np.nan)
        axes[0].plot(time, lum, label=label, linewidth=1.3)
        axes[1].plot(time, temp, label=label, linewidth=1.3)
        csv = args.output / f"{index}_{path.stem}_temperature_luminosity.csv"
        np.savetxt(csv, np.column_stack((time, temperature, luminosity)), delimiter=",",
                   header="observer_day,stella_Teff_K,Lbol_from_Mbol_erg_s", comments="")
        print(f"{label}: {len(time)} saved points; {time.min():.8g} to {time.max():.8g} observer days")
        print(f"Saved {csv.resolve()}")
    axes[0].set(yscale="log", ylabel="Bolometric luminosity [erg/s]")
    axes[1].set(ylabel="STELLA photospheric temperature [K]", xlabel="Observer time [days]")
    for ax in axes:
        ax.legend()
        ax.grid(alpha=0.2)
    destination = args.output / "temperature_luminosity.png"
    fig.savefig(destination, dpi=180)
    plt.close(fig)
    print(f"Saved {destination.resolve()}")


if __name__ == "__main__":
    main()
