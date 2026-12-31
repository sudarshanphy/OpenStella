"""Run both converters with the same cut and zoning, then copy the .dat template."""
import shutil
import subprocess
import sys

import numpy as np

from flash_mapping import DIRECTORY, SNAPSHOT, settings


def main():
    velocity, keep, combine, stem = settings()
    template = DIRECTORY / f"z37_2575_{SNAPSHOT:04d}_comb02.dat"
    if not template.is_file():
        raise FileNotFoundError(f"Missing runtime-control template: {template}")

    # The same arguments go to both converters; stop if either fails.
    for kind in ("hyd", "abn"):
        script = DIRECTORY / f"combined_{kind}_flashx_to_stella.py"
        subprocess.run([sys.executable, str(script), *sys.argv[1:]], check=True)

    hydro = np.loadtxt(DIRECTORY / (stem + ".hyd"), skiprows=1, ndmin=2)
    abundances = np.loadtxt(DIRECTORY / (stem + ".abn"), ndmin=2)
    if len(hydro) != len(abundances) or not np.array_equal(hydro[:, 0], abundances[:, 0]):
        raise ValueError("Hydro and abundance zone numbers do not match.")
    shutil.copyfile(template, DIRECTORY / (stem + ".dat"))
    print(f"\nReady: {stem}.hyd / .abn / .dat", flush=True)
    print(f"Set build_stella.py model_file to z37_model/generate_input/{stem}.hyd")


if __name__ == "__main__":
    main()
