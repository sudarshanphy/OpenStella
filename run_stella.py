#!/usr/bin/env python3
"""Run a FLASH-X-derived STELLA input pair locally or inside a cluster allocation.

Example: python3 run_stella.py z37_model/generate_input/z37_2575_0490_comb02.hyd --no-decay
The matching .abn and .dat files must be next to the supplied filename.
"""
import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

from tools import run_stella_local as engine


def numbers(line):
    return [float(x.replace("D", "e").replace("d", "e")) for x in line.split()]


def dat_record(path, label):
    lines = path.read_text().splitlines()
    indices = [i for i, line in enumerate(lines) if line.strip().startswith(label)]
    if len(indices) != 1:
        raise ValueError(f"Expected one {label!r} record in {path}")
    return numbers(lines[indices[0] + 1])


def opacity_epochs(initial_seconds, final_seconds):
    first = max(1.0, initial_seconds / 86400 * (1 + 1e-8))
    return first, max(100.0, final_seconds / 86400, first * 1.01)


def inspect_inputs(stem):
    hyd, abn, dat = [stem.with_name(stem.name + "." + ext) for ext in ("hyd", "abn", "dat")]
    for path in (hyd, abn, dat):
        if not path.is_file():
            raise ValueError(f"Missing input: {path}")
    hlines = [line for line in hyd.read_text().splitlines() if line.strip()]
    header = numbers(hlines[0])
    hydro = [numbers(line) for line in hlines[1:]]
    abundances = [numbers(line) for line in abn.read_text().splitlines() if line.strip()]
    if len(header) != 5 or not all(math.isfinite(x) for x in header):
        raise ValueError(".hyd needs a finite five-field header")
    nzone = int(header[1])
    if nzone != header[1] or nzone < 12 or nzone > 1800:
        raise ValueError("This build template supports 12 through 1800 zones")
    if header[0] <= 0 or header[2] < 0 or header[3] < 0 or header[4] <= 0:
        raise ValueError("FLASH start time and central density must be positive; core mass/radius nonnegative")
    if len(hydro) != nzone or len(abundances) != nzone:
        raise ValueError("Header, .hyd rows, and .abn rows must have matching zone counts")
    left = header[3]
    nickel_mass = 0.0
    inward = 0
    for i, (row, composition) in enumerate(zip(hydro, abundances), 1):
        if len(row) != 8 or len(composition) != 20:
            raise ValueError(f"Zone {i}: expected 8 hydro columns and 20 abundance columns")
        if not all(math.isfinite(x) for x in row + composition):
            raise ValueError(f"Zone {i}: nonfinite input")
        if row[0] != i or composition[0] != i:
            raise ValueError(f"Zone {i}: nonsequential or mismatched zone index")
        if row[1] <= 0 or row[2] <= left or row[3] <= 0 or row[4] <= 0:
            raise ValueError(f"Zone {i}: require positive mass/density/temperature and increasing radii")
        fractions = composition[4:]
        if min(fractions) < 0 or max(fractions) > 1 or abs(sum(fractions) - 1) > 5e-4:
            raise ValueError(f"Zone {i}: invalid or unnormalized mass fractions")
        geometry_mass = (4 * math.pi / 3) * (row[2] - left) * (row[2]**2 + row[2]*left + left**2) * row[3] / 1.989e33
        if abs(geometry_mass / row[1] - 1) > 1e-3:
            raise ValueError(f"Zone {i}: shell mass disagrees with radius/density geometry")
        nickel_mass += row[1] * composition[19]
        inward += row[5] < 0
        left = row[2]
    if dat_record(dat, "METH")[3] >= 0:
        raise ValueError("FLASH profiles require negative KNadap to read the supplied .xni distribution")
    target = dat_record(dat, "abs(NSTA)")[3] * 86400
    return {"hyd_start_seconds": header[0], "zones": nzone,
            "input_ni56_mass_solar": nickel_mass, "inward_zones": inward,
            "requested_end_seconds": target, "input_max_steps": int(dat_record(dat, "NSTMAX")[0])}


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("filename", type=Path, help="model .hyd, .abn, .dat, or filename stem")
    p.add_argument("--work-dir", type=Path, help="fresh output/build directory; default: stella_runs/<model>_<timestamp>")
    p.add_argument("--no-decay", action="store_true", help="set Ni56 to zero, transferring its fraction to Fe; no radioactive heating")
    p.add_argument("--launcher", choices=("auto", "srun", "mpirun"), default="auto")
    p.add_argument("--mpi-command", help="custom command with {ranks} and {exe}, e.g. 'srun --mpi=pmix -n {ranks} {exe}'")
    p.add_argument("--cc", default="gcc")
    p.add_argument("--fc", default="gfortran", help="GNU Fortran 10 or newer")
    p.add_argument("--mpifc", default="mpif90", help="matching GNU MPI wrapper; e.g. ftn on a GNU Cray environment")
    p.add_argument("--opacity-skip", type=int, default=4, help="sample composition every N zones (default: 4)")
    end = p.add_mutually_exclusive_group()
    end.add_argument("--end-time-seconds", type=float, help="absolute physical stopping time; default: TcurB from .dat")
    end.add_argument("--days", type=float, help="absolute physical stopping age in days, e.g. --days 300")
    p.add_argument("--max-steps", type=int, help="override NSTMAX in the copied .dat")
    p.add_argument("--max-seconds", type=float, help="optional wall-time cap for hydrodynamics; default: no script cap")
    p.add_argument("--small-dt", type=float, default=1e-10, help="physical seconds, not internal STELLA units")
    p.add_argument("--small-dt-steps", type=int, default=100)
    p.add_argument("--stall-seconds", type=float, default=600)
    p.add_argument("--stage", choices=("all", "prepare", "opacity", "run"), default="all")
    return p


def main():
    p = parser()
    args = p.parse_args()
    stem = args.filename.expanduser().resolve()
    if stem.suffix.lower() in (".hyd", ".abn", ".dat"):
        stem = stem.with_suffix("")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", stem.name):
        p.error("model name must be at most 40 letters, digits, underscores, or hyphens")
    args.model, args.input_dir = stem.name, stem.parent
    if args.days is not None:
        args.end_time_seconds = args.days * 86400
    args.opacity_template = engine.ROOT / "src/opacitySample.inc"
    for name in ("opacity_skip", "small_dt", "small_dt_steps", "stall_seconds", "max_steps", "max_seconds", "end_time_seconds"):
        value = getattr(args, name)
        if value is not None and (not math.isfinite(value) or value <= 0):
            p.error(f"--{name.replace('_', '-')} must be positive and finite")
    try:
        audit = inspect_inputs(stem)
        scaling = dat_record(engine.ROOT / "run/eve/sn2.eve", "expfac")
        if scaling != [1.0, 1.0, 1.0, 1.0]:
            raise ValueError("FLASH continuation expects expfac, velofac, rhofac, xnifac = 1 in run/eve/sn2.eve")
    except (ValueError, IndexError, OSError) as error:
        p.error(str(error))
    if args.opacity_skip > audit["zones"]:
        p.error("--opacity-skip cannot exceed the zone count")
    target = args.end_time_seconds if args.end_time_seconds is not None else audit["requested_end_seconds"]
    if (args.stage in ("all", "prepare") or args.end_time_seconds is not None) and target <= audit["hyd_start_seconds"]:
        p.error("stopping time must exceed the FLASH-X start time")
    args.opacity_time_bounds = opacity_epochs(audit["hyd_start_seconds"], target)
    launcher = args.launcher
    if launcher == "auto":
        launcher = "srun" if os.environ.get("SLURM_JOB_ID") else "mpirun"
    if args.mpi_command:
        if "{ranks}" not in args.mpi_command or "{exe}" not in args.mpi_command:
            p.error("--mpi-command needs both {ranks} and {exe} placeholders")
        args.mpi_argv = [x.format(ranks=6, exe="./xinsh.exe") for x in shlex.split(args.mpi_command)]
    else:
        args.mpi_argv = [launcher, "-n", "6", "./xinsh.exe"]
    if args.stage in ("all", "opacity") and launcher == "srun" and not args.mpi_command and int(os.environ.get("SLURM_NTASKS", "6")) < 6:
        p.error("the supplied opacity generator needs six MPI tasks; allocate --ntasks=6")
    if args.stage != "run":
        required = (["make", args.cc, args.fc, args.mpifc] if args.stage in ("all", "prepare") else [])
        if args.stage in ("all", "opacity"):
            required.append(args.mpi_argv[0])
        for executable in required:
            if not shutil.which(executable):
                p.error(f"Required executable not found: {executable}; load the GNU/MPI modules first")
    if args.stage != "all" and args.stage != "prepare" and not args.work_dir:
        p.error("--work-dir is required to use a previously prepared stage")
    work = (args.work_dir or Path.cwd() / "stella_runs" / (
        args.model + "_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))).resolve()
    if any(character.isspace() for character in str(work)):
        p.error("work directory cannot contain whitespace because of legacy Fortran shell commands")
    if args.stage not in ("all", "prepare"):
        setup = json.loads((work / "setup.json").read_text())
        if setup["model"] != args.model:
            p.error("model does not match --work-dir")
        if args.no_decay and not setup.get("no_decay", False):
            p.error("--no-decay must be selected at preparation time; use a fresh work directory")
        args.no_decay = setup.get("no_decay", False)
        args.opacity_time_bounds = setup.get("opacity_time_bounds_days") or (1.0, 100.0)
        effective_dat = work / "run/strad" / (args.model + ".dat")
        if args.end_time_seconds is not None:
            if args.end_time_seconds / 86400 > args.opacity_time_bounds[1] * (1 + 1e-12):
                p.error("new stopping age exceeds the prepared opacity range; prepare a new run")
            engine.edit_dat(effective_dat, "abs(NSTA)", {3: f"{args.end_time_seconds / 86400:.15e}"})
            engine.extend_output_times(effective_dat, args.end_time_seconds / 86400)
        if args.max_steps is not None:
            engine.set_step_limit(effective_dat, args.max_steps)
        target = dat_record(effective_dat, "abs(NSTA)")[3] * 86400
        if target <= audit["hyd_start_seconds"]:
            p.error("prepared stopping time does not exceed the FLASH-X start time")
    env = os.environ.copy()
    env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    print(f"Model: {args.model}\nWork directory: {work}\nFLASH start: {audit['hyd_start_seconds']} s\n"
          f"Requested stop: {target} s\nInput Ni56 mass: {audit['input_ni56_mass_solar']:.8e} Msun\n"
          f"Decay: {'disabled' if args.no_decay else 'supplied Ni56 profile, with no artificial floor'}\n"
          f"Opacity ages: {args.opacity_time_bounds[0]:.9g} to {args.opacity_time_bounds[1]:.9g} days\n"
          f"Opacity command: {shlex.join(args.mpi_argv)}", flush=True)
    if args.stage in ("all", "prepare"):
        engine.prepare(args, work, env)
        (work / "input_audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    if args.stage in ("all", "opacity"):
        engine.opacity(args, work, env)
    if args.stage in ("all", "run"):
        result = engine.evolve(args, work, env)
        effective_dat = work / "run/strad" / (args.model + ".dat")
        target = dat_record(effective_dat, "abs(NSTA)")[3] * 86400
        maximum = int(dat_record(effective_dat, "NSTMAX")[0])
        log = (work / "logs/stella.log").read_text(errors="replace")
        fatal = bool(re.search(r"Fortran runtime error|H=HMIN: KFLAG=|STRUCTURALLY singular|SIGSEGV", log))
        last = result["last_progress"]
        completed = bool(result["exit_code"] == 0 and not fatal and last and last[1] >= target * (1 - 1e-10))
        result.update(completed=completed, requested_end_seconds=target)
        if fatal:
            result["reason"] = "solver_failure"
        elif not completed and result["reason"] == "process_exit" and last and last[0] >= maximum:
            result["reason"] = "step_limit_reached"
        elif completed:
            result["reason"] = "requested_end_time_reached"
        (work / "run_status.json").write_text(json.dumps(result, indent=2) + "\n")
        print(f"{'Completed' if completed else 'Stopped before the requested end'}: {result['reason']}\n"
              f"Status: {work / 'run_status.json'}", flush=True)
        return 0 if completed else 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
