#!/usr/bin/env python3
"""Convert GNU STELLA .crv output to one CSV; no plotting dependencies.

Columns recover .tt's saved Teff and Mbol. Lbol is the inverse of the
solver's Mbol conversion, not the separate .ph -> .lbol spectral integral.
Times are saved observer days; no additional time offset is applied.
"""
import argparse
import csv
from pathlib import Path
import struct
import warnings


def convert_crv(source, destination):
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("Input and output must be different files")
    rows = []
    with source.open("rb") as stream:
        while True:
            marker = stream.read(4)
            if not marker:
                break
            if len(marker) != 4:
                warnings.warn("Skipping incomplete final record; copy again later")
                break
            length, = struct.unpack("<i", marker)
            if not 4 <= length <= 32004 or (length - 4) % 32:
                raise ValueError("Expected GNU little-endian, 4-byte .crv record markers")
            payload = stream.read(length)
            footer = stream.read(4)
            if len(payload) != length or len(footer) != 4:
                warnings.warn("Skipping incomplete final record; copy again later")
                break
            if footer != marker:
                raise ValueError("Corrupt .crv: record markers do not match")
            count, = struct.unpack_from("<i", payload)
            if count < 0 or length != 4 + 32 * count:
                raise ValueError("Corrupt .crv: saved-point count does not match")
            for time, temp, radius, velocity, mbol, mu, mb, mv in struct.iter_unpack("<8f", payload[4:]):
                luminosity = 3.86e33 * 10.0 ** ((4.75 - mbol) / 2.5)
                rows.append((time, temp * 1000.0, mbol, luminosity))
    if not rows:
        raise ValueError("No complete saved points yet; copy the .crv again later")
    with destination.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["observer_day", "stella_Teff_K", "Mbol", "Lbol_from_Mbol_erg_s"])
        writer.writerows(rows)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="STELLA .crv file")
    parser.add_argument("output", nargs="?", type=Path, help="CSV output; defaults to INPUT.csv")
    args = parser.parse_args()
    destination = args.output or args.input.with_suffix(".csv")
    try:
        count = convert_crv(args.input, destination)
    except (OSError, ValueError, OverflowError) as error:
        parser.error(str(error))
    print(f"Saved {count} rows to {destination}")


if __name__ == "__main__":
    main()
