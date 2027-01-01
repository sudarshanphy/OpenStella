"""Conservative continuation of the GNU serial STELLA binary checkpoint format.

Restart into a fresh directory using the stopped run's own executable and tables.
Incomplete or inconsistent checkpoint sets are rejected, never silently repaired.
The legacy solver rebuilds its integration history and Eddington factors, so this
is a cold continuation and still needs scientific comparison to a continuous run.
"""
from itertools import zip_longest
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct

from tools import stella_workflow as workflow


def records(path):
    """Read GNU little-endian sequential records with four-byte record markers."""
    with path.open("rb") as stream:
        while marker := stream.read(4):
            if len(marker) != 4:
                raise ValueError(f"Truncated checkpoint marker in {path}")
            size, = struct.unpack("<i", marker)
            if size < 0 or size > path.stat().st_size - stream.tell() - 4:
                raise ValueError(f"Truncated or unsupported checkpoint record in {path}")
            payload = stream.read(size)
            if stream.read(4) != marker:
                raise ValueError(f"Mismatched checkpoint record markers in {path}")
            yield payload


def profile(payload, zones, groups, observer_groups):
    """Decode only the supported src/stradio.trf layout; verify its full size."""
    if len(payload) < 36:
        raise ValueError("Checkpoint profile is too short")
    time, step, tail, nzone, order, krad, ncnd, nfrus = struct.unpack_from("<d7i", payload)
    if (step < 1 or not 2 <= nzone <= zones or not 0 <= ncnd <= nzone
            or not 1 <= nfrus <= groups or krad != (nzone - ncnd) * nfrus
            or not 0 <= order <= 4):
        raise ValueError("Checkpoint dimensions/order do not match the prepared build")
    variables = 3 * nzone + 2 * krad
    real_offset = 12 + 4 * (6 + zones)  # NREG is an array of compiled Mzon size.
    state_offset = real_offset + 8 * (25 + 2 * zones + 4 + 15 * zones)
    integer_count = 15 + groups + groups * zones
    real_count = 18 + 5 + 3 + (groups + 1) + 2 * groups + observer_groups + 7
    expected = state_offset + 8 * variables + 4 * integer_count + 8 * real_count
    if len(payload) != expected:
        raise ValueError("Unsupported checkpoint layout or mismatched compiled dimensions")
    units = struct.unpack_from("<25d", payload, real_offset)
    utime = units[13]
    state = struct.unpack_from(f"<{variables}d", payload, state_offset)
    if (not math.isfinite(time) or time <= 0 or not math.isfinite(utime) or utime <= 0
            or not all(math.isfinite(value) for value in state)
            or any(value <= 0 for value in state[:nzone])
            or any(b <= a for a, b in zip(state[:nzone], state[1:nzone]))
            or any(value <= 0 for value in state[2*nzone:3*nzone])):
        raise ValueError("Nonphysical or nonfinite checkpoint state")
    if not math.isfinite(time * utime):
        raise ValueError("Nonfinite checkpoint physical time")
    return {"step": step, "time_seconds": time * utime, "zones": nzone}


def inspect_checkpoints(root, model, setup):
    paths = [root / "run/strad" / f"{model}.{ext}" for ext in ("prf", "crv", "dep", "flx")]
    last = None
    count = 0
    for batch in zip_longest(*(records(path) for path in paths)):
        if any(item is None for item in batch):
            raise ValueError("Checkpoint .prf/.crv/.dep/.flx record counts differ; restore a complete set")
        prf, crv, dep, flx = batch
        current = profile(prf, setup["zones"], setup["frequency_groups"],
                          setup["observer_frequency_capacity"])
        if last and (current["step"] < last["step"] or current["time_seconds"] < last["time_seconds"]):
            raise ValueError("Checkpoint profile steps/times run backward")
        if min(len(crv), len(dep), len(flx)) < 4:
            raise ValueError("Checkpoint output record is too short")
        saved, = struct.unpack_from("<i", crv)
        flux_width = 8 + 8 * setup["observer_frequency_capacity"]
        if (not 0 <= saved <= 1000 or len(crv) != 4 + 32 * saved
                or len(dep) != 4 + 8 * saved or len(flx) != 4 + flux_width * saved
                or struct.unpack_from("<i", dep)[0] != saved
                or struct.unpack_from("<i", flx)[0] != saved):
            raise ValueError("Inconsistent checkpoint output batches")
        for index in range(saved):
            curve_time, = struct.unpack_from("<f", crv, 4 + 32 * index)
            flux_time, active = struct.unpack_from("<fi", flx, 4 + flux_width * index)
            if (not math.isfinite(curve_time) or curve_time != flux_time
                    or not 1 <= active <= setup["observer_frequency_capacity"]):
                raise ValueError("Curve and flux checkpoints do not match")
        last = current
        count += 1
    if last is None:
        raise ValueError("No complete saved checkpoint exists")
    return {**last, "records": count}


def skip_old_outputs(path, checkpoint_seconds, target_seconds):
    """Avoid the legacy %ALO backward extrapolation after a cold restart.

    Use proper time as a conservative cutoff: observer time is earlier by R/c.
    The short interval between the two cutoffs may have fewer scheduled outputs.
    Regular step and flux diagnostics are unaffected.
    """
    lines = path.read_text().splitlines()
    index = next(i for i, line in enumerate(lines) if line.strip().startswith("NTO then"))
    count = int(lines[index + 1])
    # The supported runner writes one time per line and uses the default NTO=0.
    times = [float(value.strip().replace("D", "e").replace("d", "e"))
             for value in lines[index + 2:index + 2 + abs(count)]]
    if count <= 0 or count > 80 or len(times) != count or not all(math.isfinite(x) for x in times):
        raise ValueError("Unsupported prescribed output schedule")
    if any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("Prescribed output times must increase")
    future = [value for value in times if value * 86400 > checkpoint_seconds]
    if not future:
        future = [target_seconds / 86400]
    lines[index + 1:index + 2 + count] = [str(len(future)), *(f"{x:.15e}" for x in future)]
    path.write_text("\n".join(lines) + "\n")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare_restart(settings):
    source = Path(settings["source_dir"]).expanduser().resolve()
    if not (source / "run_status.json").is_file():
        raise ValueError("source_dir must be a stopped run with run_status.json; stop its solver first")
    standard = {key: value for key, value in settings.items() if key not in ("source_dir", "restart_build_dir")}
    standard["build_dir"] = str(source)  # Reuse this run's binary and opacity, never the latest build.
    run = workflow.load_prepared_run(standard)
    setup = json.loads((source / "setup.json").read_text())
    if setup.get("fixed_form_flags") != workflow.engine.FIXED:
        raise ValueError("Restart supports the standard GNU serial runner build only")
    executable = source / "run/strad/xstella6y12m.exe"
    if settings.get("restart_build_dir") is not None:
        corrected = Path(settings["restart_build_dir"]).expanduser().resolve()
        prepared = json.loads((corrected / "setup.json").read_text())
        identity = ("model", "zones", "frequency_groups", "observer_frequency_capacity",
                    "no_decay", "opacity_skip", "opacity_time_bounds_days",
                    "effective_input_sha256", "fixed_form_flags", "free_form_flags")
        if (not (corrected / "build_complete.json").is_file()
                or any(key not in setup or prepared.get(key) != setup[key] for key in identity)
                or (corrected / "src/zone.inc").read_bytes() != (source / "src/zone.inc").read_bytes()):
            raise ValueError("restart_build_dir must match the source model, grid, physics, and effective inputs")
        executable = corrected / "run/strad/xstella6y12m.exe"
    if b"STELLA_RESTART_IO_V1" not in executable.read_bytes():
        raise ValueError("Solver lacks the restart I/O fix: rebuild the matching model with this checkout, "
                         "then set restart_build_dir to that completed build")
    checkpoint = inspect_checkpoints(source, run.args.model, setup)
    if run.target_seconds <= checkpoint["time_seconds"]:
        raise ValueError("Restart end age must be later than the saved checkpoint")
    model = run.args.model
    dat_source = source / f"run/strad/{model}.dat"
    lines = dat_source.read_text().splitlines()
    index = next(i for i, line in enumerate(lines) if line.strip().startswith("THRMAT"))
    controls = lines[index + 1].split()
    if controls[2].strip('.').upper() not in ("F", "FALSE") or controls[5].strip('.').upper() not in ("F", "FALSE"):
        raise ValueError("Restart requires CONV=F and Givdtl=F")
    nsta, nstb = workflow.dat_record(dat_source, "abs(NSTA)")[:2]
    if nsta >= 0 or nstb >= 0:
        raise ValueError("Restart supports normal negative NSTA/NSTB runs only")
    names = [f"run/strad/{model}.{ext}" for ext in ("prf", "crv", "dep", "flx")]
    before = {name: digest(source / name) for name in names}
    workflow.stage_run_files(run)
    shutil.copy2(executable, run.work / "run/strad/xstella6y12m.exe")
    for name in names:
        shutil.copy2(source / name, run.work / name)
    if any(digest(run.work / name) != before[name] or digest(source / name) != before[name] for name in names):
        raise ValueError("Checkpoint changed while staging; stop the source solver before restarting")
    workflow.update_run_controls(run)
    dat = run.work / f"run/strad/{model}.dat"
    workflow.engine.edit_dat(dat, "abs(NSTA)", {0: -(checkpoint["step"] + 2), 1: -1})
    step_controls = workflow.dat_record(dat, "NSTMAX")
    debug_after = checkpoint["step"] + int(step_controls[0]) + int(step_controls[4]) + 1
    workflow.engine.edit_dat(dat, "NSTMAX", {1: max(int(step_controls[1]), debug_after)})
    skip_old_outputs(dat, checkpoint["time_seconds"], run.target_seconds)
    run.audit["restart_step"] = checkpoint["step"]
    manifest = {"source_dir": str(source), "restart_executable": str(executable),
                "checkpoint": checkpoint, "checkpoint_sha256": before,
                "executable_sha256": digest(run.work / "run/strad/xstella6y12m.exe"),
                "method": "legacy_cold_restart", "scientific_equivalence_validated": False}
    (run.work / "restart.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Restarting saved step {checkpoint['step']} at {checkpoint['time_seconds']:.9g} s.\n"
          f"Source preserved: {source}\nDestination: {run.work}\n"
          "Cold restart: compare scientific results against uninterrupted evolution.", flush=True)
    return run
