# OpenStella
OpenStella -- a public version of radiation hydro package STELLA for supernova simulations

Start with the [user and developer guide](docs/USER_GUIDE.md) for the source
layout, physics, input formats and options, opacity tables, outputs, and
validation of the FLASH-X continuation workflow in this checkout.

For editable Python settings, PBS/Slurm submission, zero-radioactivity models,
and opacity-age handling, see [CLUSTER_RUN_GUIDE.md](CLUSTER_RUN_GUIDE.md).

For the local build helper, FLASH-X conversion scripts, initial-time conventions,
and diagnostic stopping limits, see [LOCAL_RUN_GUIDE.md](LOCAL_RUN_GUIDE.md).

Edit build-time choices in `build_stella.py`, run it to completion, then run
`run_stella.py` for serial hydro. Both take no command-line arguments; their
SETTINGS dictionaries are documented in [the settings reference](docs/reference/SETTINGS.md).

Set `build_dir` in `build_stella.py` to choose a named build directory;
`None` generates a name under `.stella_builds/`. `run_stella.py`
has an `output_dir` setting; it stages a lean runtime folder from the latest
successful build. An explicit `build_dir` can select another saved build.

To continue a stopped run, edit `source_dir`, a new `output_dir`, and optional
`end_days` in `restart_stella.py`, then run `python3 restart_stella.py` on one core.
Older solvers require a matching corrected build in `restart_build_dir`.
This preserves the source and performs a legacy cold restart. See the
[restart limits and validation](docs/reference/TROUBLESHOOTING_AND_VALIDATION.md#5-restarts-and-scheduler-stops)
before using resumed results for science.
