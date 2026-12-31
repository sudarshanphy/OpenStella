#!/usr/bin/env python3
"""Build and run one STELLA model in a fresh, isolated directory.

The source checkout and supplied model files are never overwritten. See
LOCAL_RUN_GUIDE.md for the model, opacity, time, and stopping conventions.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]
FIXED = "-c -O2 -g -ffixed-line-length-none -fno-automatic -std=legacy -fallow-argument-mismatch"
FREE = "-c -O2 -g -ffree-form -ffree-line-length-none -std=legacy -fallow-argument-mismatch"
BASE = "kinds.o math_constants.o phys_constants.o stl_units.o glob_matching.o string_utilities.o string_tools.o cp_files.o chem_data.o stella_config.o"


def grid_counts(zone_text):
    """Distinguish legacy frequency aliases from actual compiled dimensions."""
    active = "\n".join(line.split("--", 1)[0] for line in zone_text.splitlines())
    def alias(name):
        return int(re.findall(r"@" + name + r"\s+(\d+)", active, re.I)[-1])
    extra = int(re.search(r"NFREQ\s*=\s*@Nfreq\s*\+\s*(\d+)", active, re.I)[1])
    return {"frequency_base_alias": alias("Nfreq"),
            "frequency_groups": alias("Nfreq") + extra,
            "observer_frequency_capacity": alias("Mfreq"),
            "opacity_temperature_points": alias("Ntab"),
            "opacity_density_points": alias("Ntab"),
            "opacity_epochs": alias("Ns")}


def configure_frequency_grid(zone_text, groups):
    """Set actual transport count and matching observer capacity in a run copy."""
    if groups is None:
        return zone_text
    if type(groups) is not int or not 40 <= groups <= 200:
        raise ValueError("--frequency-groups must be an integer from 40 through 200")
    for name, value in (("Nfreq", groups - 4), ("Mfreq", groups + 30)):
        pattern = r"(?m)^([ \t]*(?:_Define[ \t]+)?@" + name + r"[ \t]+)\d+"
        zone_text, count = re.subn(pattern, lambda match: match[1] + str(value), zone_text)
        if count != 1:
            raise ValueError(f"Expected one active @{name} alias in zoneSample.inc")
    if grid_counts(zone_text)["frequency_groups"] != groups:
        raise ValueError("Frequency template does not use the expected NFREQ=@Nfreq+4 layout")
    return zone_text


def edit_dat(path, label, changes):
    """Change selected fields in the numeric record following a .dat label."""
    lines = path.read_text().splitlines()
    found = [i for i, line in enumerate(lines) if line.strip().startswith(label)]
    if len(found) != 1:
        raise ValueError(f"Expected one {label!r} record in {path}")
    index = found[0] + 1
    fields = lines[index].split()
    for column, value in changes.items():
        fields[column] = str(value)
    lines[index] = "   ".join(fields)
    path.write_text("\n".join(lines) + "\n")


def extend_output_times(path, end_days):
    """Extend the prescribed output schedule while respecting KOMAX=80."""
    lines = path.read_text().splitlines()
    index = next(i for i, line in enumerate(lines) if line.strip().startswith("NTO then"))
    count = int(lines[index + 1].strip())
    finish = index + 2
    times = []
    while len(times) < count:
        if lines[finish].strip():
            times.append(float(lines[finish].strip().replace("D", "e").replace("d", "e")))
        finish += 1
    if count > 80 or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("Output times must increase and fit KOMAX=80")
    if times[-1] >= end_days:
        return
    available = 80 - count
    if available < 1:
        raise ValueError("No free prescribed output slots remain; shorten the .dat schedule")
    # Keep existing early outputs and add roughly five-day late outputs.
    extra = min(available, max(1, math.ceil((end_days - times[-1]) / 5)))
    beginning = times[-1]
    times.extend(beginning + (end_days - beginning) * i / extra for i in range(1, extra + 1))
    lines[index + 1:finish] = [str(len(times)), *(f"{x:.12e}" for x in times)]
    path.write_text("\n".join(lines) + "\n")


def zero_ni56(path):
    """Move radioactive Ni56 to the Fe proxy without losing abundance mass."""
    converted = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        values = [float(x.replace("D", "e").replace("d", "e")) for x in line.split()]
        if len(values) != 20:
            raise ValueError("Ni56 conversion requires the standard 20-column .abn format")
        values[17] += values[19]
        values[19] = 0.0
        converted.append(str(int(values[0])) + " " + " ".join(f"{x:.12e}" for x in values[1:]))
    path.write_text("\n".join(converted) + "\n")


def set_step_limit(path, limit):
    lines = path.read_text().splitlines()
    index = next(i for i, line in enumerate(lines) if line.strip().startswith("NSTMAX"))
    fields = lines[index + 1].split()
    # Avoid activating enormous Jacobian debug dumps partway through a long job.
    debug_after = max(int(fields[1]), limit + abs(int(fields[4])) + 1)
    edit_dat(path, "NSTMAX", {0: limit, 1: debug_after})


def command(argv, cwd, log, env, input_text=None):
    print(f"Running {' '.join(map(str, argv))}\n  log: {log}", flush=True)
    with open(log, "w") as stream:
        options = ({"input": input_text, "text": True} if input_text is not None
                   else {"stdin": subprocess.DEVNULL})
        subprocess.run(argv, cwd=cwd, env=env, stdout=stream,
                       stderr=subprocess.STDOUT, check=True, **options)


def prepare_files(args, work, env):
    """Copy sources/inputs and write the selected grids and run controls."""
    if work.exists():
        raise SystemExit(f"Refusing to overwrite existing directory: {work}")
    inputs = args.input_dir.resolve()
    files = [inputs / f"{args.model}.{ext}" for ext in ("hyd", "abn", "dat")]
    for path in files:
        if not path.is_file():
            raise SystemExit(f"Missing input: {path}")
    header = files[0].read_text().splitlines()[0].split()
    nzone = int(header[1])
    if not math.isfinite(float(header[0])) or float(header[0]) <= 0:
        raise SystemExit("An already evolved FLASH model requires a positive .hyd start time.")
    if len(files[0].read_text().splitlines()) - 1 != nzone:
        raise SystemExit(".hyd zone count does not match its header")
    if sum(bool(line.strip()) for line in files[1].read_text().splitlines()) != nzone:
        raise SystemExit(".abn zone count does not match .hyd")
    work.mkdir(parents=True)
    for name in ("src", "strad", "eve", "vladsf", "sparse", "obj", "run", "modmake", "trefor"):
        shutil.copytree(ROOT / name, work / name, ignore=shutil.ignore_patterns(
            "*.o", "*.mod", "*.exe", "*.lst", "__pycache__"))
    (work / "res").mkdir()
    (work / "logs").mkdir()
    for path in files[:2]:
        shutil.copy2(path, work / "modmake" / path.name)
    shutil.copy2(files[2], work / "run/strad" / files[2].name)
    dat = work / "run/strad" / files[2].name
    no_decay = getattr(args, "no_decay", False)
    if no_decay:
        # Preserve the total abundance and Eve's Fe proxy for the EOS.
        abn = work / "modmake" / files[1].name
        zero_ni56(abn)
        edit_dat(dat, "AMNI", {0: "0.d0", 1: "0.d0"})
    if getattr(args, "end_time_seconds", None) is not None:
        edit_dat(dat, "abs(NSTA)", {3: f"{args.end_time_seconds / 86400:.15e}"})
        extend_output_times(dat, args.end_time_seconds / 86400)
    if getattr(args, "max_steps", None) is not None:
        set_step_limit(dat, args.max_steps)
    zone = (work / "src/zoneSample.inc").read_text()
    zone = configure_frequency_grid(zone, getattr(args, "frequency_groups", None))
    zone, count = re.subn(r"(?m)^PARAMETER\(Mzon=\d+\);", f"PARAMETER(Mzon={nzone});", zone)
    if count != 1:
        raise SystemExit("Could not set Mzon in zoneSample.inc")
    (work / "src/zone.inc").write_text(zone)
    opacity_time_bounds = getattr(args, "opacity_time_bounds", None)
    if opacity_time_bounds is not None:
        beginning, ending = [f"{math.log10(value):.16e}".replace("e", "d") for value in opacity_time_bounds]
        for name in ("ronfitab.trf", "ronfndec.trf"):
            path = work / "vladsf" / name
            text, count = re.subn(r"data daybegl/[^/]+/,\s*dayendl/[^/]+/;",
                                 f"data daybegl/{beginning}/, dayendl/{ending}/;", path.read_text())
            if count != 1:
                raise ValueError(f"Could not configure opacity epochs in {name}")
            path.write_text(text)
    # Preserve the checkout's opacity sampling when reproducing a failure.
    # A different supplied template can be selected explicitly for later runs.
    if args.opacity_template:
        shutil.copy2(args.opacity_template.resolve(), work / "src/opacity.inc")
    elif not (work / "src/opacity.inc").exists():
        shutil.copy2(work / "src/opacitySample.inc", work / "src/opacity.inc")
    if getattr(args, "opacity_skip", None) is not None:
        opacity_inc = work / "src/opacity.inc"
        text = opacity_inc.read_text()
        start = text.index("Character*80")
        opacity_inc.write_text(f"_Define @skip {args.opacity_skip}    -- composition sampling stride\n          ;\n" + text[start:])
    rc = (work / "trefor/trfrc.castor").read_text()
    (work / "obj/.trfrc").write_text(rc)
    for include in (work / "src").glob("*.inc"):
        (work / "obj" / include.name).symlink_to(include)
    # Add telemetry only; leave equations, timesteps, and solver tolerances intact.
    stella = work / "strad/stradsep5tt.trf"
    source = stella.read_text()
    if source.count("    CALL BEGIN;") != 1:
        raise SystemExit("Could not locate telemetry initialization point")
    source = source.replace("    CALL BEGIN;", "    open(unit=98,file='progress.tsv',status='replace');\n    CALL BEGIN;", 1)
    token = "     NSTEP=NSTEP+1;"
    if source.count(token) != 1:
        raise SystemExit("Could not locate accepted-step telemetry point")
    source = source.replace(token, token + "\n     write(98,'(i10,1x,1p,3e24.15)') NSTEP,T*UTIME,HUSED*UTIME,H*UTIME;\n     call flush(98);")
    stella.write_text(source)
    metadata = {"source": str(ROOT), "model": args.model, "input_dir": str(inputs),
                "hyd_start_seconds": float(header[0]), "zones": nzone,
                "opacity_template": str(args.opacity_template or ROOT / "src/opacity.inc"),
                **grid_counts(zone),
                "fixed_form_flags": FIXED, "free_form_flags": FREE,
                "no_decay": no_decay,
                "opacity_skip": getattr(args, "opacity_skip", None),
                "mpi_command": getattr(args, "mpi_argv", None),
                "opacity_time_bounds_days": opacity_time_bounds,
                "original_input_sha256": {p.suffix: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                "effective_input_sha256": {
                    p.suffix: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in [work / "modmake" / files[0].name, work / "modmake" / files[1].name, dat]},
                "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()}
    (work / "setup.json").write_text(json.dumps(metadata, indent=2) + "\n")


def compile_programs(args, work, env, stella_target="stella6y12m", opacity_target="inner"):
    """Build Trefor, Eve, the opacity generator, and serial STELLA."""
    command(["make", "CC=" + getattr(args, "cc", "gcc"), "CCOPT=-std=gnu89", "conf", "all", "all95"], work / "trefor", work / "logs/trefor-build.log", env, input_text="Y\n")
    env["PATH"] = str(work / "trefor") + os.pathsep + env["PATH"]
    common = ["SYSTYPE=gfortran", "FC=" + getattr(args, "fc", "gfortran"), "FFLAGS_FIX=" + FIXED, "FFLAGS=" + FREE]
    command(["make", "-f", "Stellaf90.mak", *common, "eve2", stella_target], work / "obj", work / "logs/stella-build.log", env)
    command(["make", "-f", "rparlnx.mak", "FC=" + getattr(args, "mpifc", "mpif90"), "FFLAGS_FIX=" + FIXED,
             "FFLAGS=" + FREE, *BASE.split(), "rad_photo_cross_section.o", opacity_target],
            work / "obj", work / "logs/opacity-build.log", env)
    # Original makefiles ignore errors, so check logs and final binaries explicitly.
    for logfile in (work / "logs").glob("*-build.log"):
        text = logfile.read_text(errors="replace")
        if re.search(r"(?m)^(?:Fatal )?Error:|undefined reference|cannot find .*\.o|No rule to make", text):
            raise SystemExit(f"Compilation failed; see {logfile}")
    for exe in ("run/eve/eve2.exe", "run/strad/xstella6y12m.exe", "run/vladsf/xinsh.exe"):
        if not (work / exe).is_file():
            raise SystemExit(f"Build did not produce {exe}")


def write_stella_driver(path, model):
    """Keep all five filenames inside STELLA's character*160 input record."""
    record = f"{model} {model}.res {model} {model} {model}.1"
    if len(record) > 160:
        raise ValueError("Model name is too long for STELLA's 160-character filename record")
    path.write_text("Run Results Model Nickel Opacity\n" + record + "\n")


def initialize_model(args, work, env):
    """Select filenames in the driver files, then run Eve."""
    for subdir, template, target, old in (
        ("eve", "evehead.1", "eve.1", "testh"),
        ("vladsf", "ronfhead.1", "ronfict.1", "testh"),
    ):
        folder = work / "run" / subdir
        (folder / target).write_text((folder / template).read_text().replace(old, args.model))
    folder = work / "run/strad"
    write_stella_driver(folder / "strad.1", args.model)
    atom = work / "run/vladsf/lineatom.dat"
    if not atom.exists():
        atom.symlink_to(work / "vladsf/lineatom.dat")
    command(["./eve2.exe"], work / "run/eve", work / "logs/eve.log", env)
    for ext in ("mod", "xni"):
        if not (work / "run/eve" / f"{args.model}.{ext}").is_file():
            raise SystemExit(f"Eve failed to produce {ext}; see logs/eve.log")
    setup = json.loads((work / "setup.json").read_text())
    print(f"Prepared {args.model}: {setup['zones']} zones, t={setup['hyd_start_seconds']} seconds", flush=True)


def prepare(args, work, env):
    """Complete preparation for the older local helper."""
    prepare_files(args, work, env)
    compile_programs(args, work, env)
    initialize_model(args, work, env)


def opacity(args, work, env):
    argv = getattr(args, "mpi_argv", None) or ["mpirun", "--oversubscribe", "--mca", "btl", "self,vader", "--mca", "pml", "ob1", "-n", "6", "./xinsh.exe"]
    command(argv,
            work / "run/vladsf", work / "logs/opacity.log", env)
    check_tables(args, work)


def check_tables(args, work):
    for suffix in ("1", "2", "3", "4", "5", "6", "ab"):
        path = work / "run/vladsf" / f"{args.model}.{suffix}"
        if not path.exists() or path.stat().st_size == 0:
            raise SystemExit(f"Missing or empty opacity table: {path}")


def evolve(args, work, env):
    if (work / "run_status.json").exists():
        raise SystemExit("This directory already has a recorded run; prepare a fresh directory.")
    check_tables(args, work)
    env.update(HOMEStella=str(work), GFORTRAN_UNBUFFERED_ALL="y")
    progress = work / "run/strad/progress.tsv"
    started = time.monotonic()
    last_change = started
    last_step = 0
    streak = 0
    last = None
    last_step_offset = 0
    small_dt_triggered = False
    reason = "process_exit"
    stopped_by_signal = []
    def on_signal(signum, frame):
        stopped_by_signal.append(signum)
    previous_handlers = {sig: signal.signal(sig, on_signal) for sig in (signal.SIGTERM, signal.SIGINT)}
    with (work / "logs/stella.log").open("w") as log:
        proc = subprocess.Popen(["./xstella6y12m.exe"], cwd=work / "run/strad", env=env,
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            while proc.poll() is None:
                time.sleep(1)
                if progress.exists():
                    with progress.open() as stream:
                        stream.seek(last_step_offset)
                        for line in iter(stream.readline, ""):
                            if not line.endswith("\n"):
                                stream.seek(last_step_offset)
                                break
                            last_step_offset = stream.tell()
                            values = line.split()
                            if len(values) != 4:
                                continue
                            try:
                                row = [int(values[0]), *map(float, values[1:])]
                            except ValueError:
                                continue
                            last = row
                            if row[0] > last_step:
                                last_step = row[0]
                                last_change = time.monotonic()
                                streak = streak + 1 if abs(row[2]) < args.small_dt else 0
                                small_dt_triggered = small_dt_triggered or streak >= args.small_dt_steps
                if stopped_by_signal:
                    reason = "signal_" + signal.Signals(stopped_by_signal[0]).name
                elif last and (not all(math.isfinite(x) for x in last)):
                    reason = "nonfinite_progress"
                elif small_dt_triggered:
                    reason = "sustained_small_timestep"
                elif time.monotonic() - last_change > args.stall_seconds:
                    reason = "no_accepted_step_timeout"
                elif args.max_seconds is not None and time.monotonic() - started > args.max_seconds:
                    reason = "wall_time_limit"
                else:
                    continue
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                break
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            for sig, previous in previous_handlers.items():
                signal.signal(sig, previous)
    # Capture the final row even if the solver exited between monitor polls.
    if progress.exists():
        lines = progress.read_text().splitlines()
        if lines:
            values = lines[-1].split()
            if len(values) == 4:
                try:
                    last = [int(values[0]), *map(float, values[1:])]
                except ValueError:
                    pass
    result = {"model": args.model, "reason": reason, "exit_code": proc.returncode,
              "elapsed_seconds": time.monotonic() - started, "last_progress": last,
              "progress_columns": ["step", "time_seconds", "accepted_dt_seconds", "next_dt_seconds"],
              "small_dt_seconds": args.small_dt, "small_dt_steps": args.small_dt_steps}
    (work / "run_status.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--stage", choices=("all", "prepare", "opacity", "run"), default="all")
    parser.add_argument("--opacity-template", type=Path,
                        help="optional replacement for the checkout's opacity.inc")
    parser.add_argument("--small-dt", type=float, default=1e-10)
    parser.add_argument("--small-dt-steps", type=int, default=100)
    parser.add_argument("--stall-seconds", type=float, default=180)
    parser.add_argument("--max-seconds", type=float, default=1800)
    args = parser.parse_args()
    if min(args.small_dt, args.small_dt_steps, args.stall_seconds, args.max_seconds) <= 0:
        parser.error("stopping thresholds and durations must be positive")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.model):
        parser.error("model must contain only letters, digits, underscores, or hyphens")
    work = args.work_dir.resolve()
    env = os.environ.copy()
    if args.stage in ("all", "prepare"):
        prepare(args, work, env)
    else:
        metadata = json.loads((work / "setup.json").read_text())
        if metadata["model"] != args.model:
            parser.error("model does not match the prepared work directory")
    if args.stage in ("all", "opacity"):
        opacity(args, work, env)
    if args.stage in ("all", "run"):
        evolve(args, work, env)


if __name__ == "__main__":
    main()
