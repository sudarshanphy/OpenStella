"""Shared validation and phase implementations for build_stella/run_stella.

Scientific equations remain in Fortran. Public entry scripts contain the user
settings and phase order; this module keeps file checks and monitoring shared.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import tempfile
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from types import SimpleNamespace

from tools import run_stella_local as engine

BUILD_ROOT = engine.ROOT / ".stella_builds"

# Routine compiler and monitoring choices. The entry scripts expose only the
# settings normally changed between models. These remain overridable in Python.
BUILD_DEFAULTS = {
    "end_time_seconds": None,
    "cc": "gcc",
    "fc": "gfortran",
    "mpifc": "mpif90",
    "launcher": "auto",
}
RUN_DEFAULTS = {
    "end_time_seconds": None,
    "max_steps": 10_000_000,
    "max_seconds": None,
    "small_dt": 1e-10,
    "small_dt_steps": 100,
    "stall_seconds": 600,
}


@dataclass
class Run:
    args: SimpleNamespace
    work: Path
    env: dict
    audit: dict
    target_seconds: float
    frequency_groups: int


def merge_settings(defaults, overrides=None):
    selected = defaults.copy()
    if overrides is not None:
        unknown = set(overrides) - set(selected)
        if unknown:
            raise ValueError("Unknown settings: " + ", ".join(sorted(unknown)))
        selected.update(overrides)
    return selected


def positive(name, value, optional=False, integer=False):
    if optional and value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be positive and finite")
    if integer and type(value) is not int:
        raise ValueError(f"{name} must be an integer")


def stopping_seconds(args):
    if args.end_days is not None and args.end_time_seconds is not None:
        raise ValueError("Choose end_days OR end_time_seconds; set the other to None")
    positive("end_days", args.end_days, optional=True)
    positive("end_time_seconds", args.end_time_seconds, optional=True)
    return args.end_days*86400 if args.end_days is not None else args.end_time_seconds


def output_path(value):
    if not value:
        raise ValueError("Set output_dir")
    path = Path(value).expanduser().resolve()
    if any(character.isspace() for character in str(path)):
        raise ValueError("output_dir cannot contain whitespace because of legacy Fortran shell commands")
    return path


def environment():
    env = os.environ.copy()
    env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    return env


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


def configure_build(settings):
    """Validate original inputs and build settings without writing any files."""
    args = SimpleNamespace(**settings)
    if type(args.no_decay) is not bool:
        raise ValueError("no_decay must be True or False")
    positive("opacity_skip", args.opacity_skip, integer=True)
    args.end_time_seconds = stopping_seconds(args)
    stem = Path(args.model_file).expanduser()
    if not stem.is_absolute():
        stem = engine.ROOT / stem
    stem = stem.resolve()
    if stem.suffix.lower() in (".hyd", ".abn", ".dat"):
        stem = stem.with_suffix("")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", stem.name):
        raise ValueError("model name must be at most 40 letters, digits, underscores, or hyphens")
    args.model, args.input_dir = stem.name, stem.parent
    args.max_steps = None  # The hydro runner selects its own runtime step budget.
    args.opacity_template = engine.ROOT / "src/opacitySample.inc"
    grid = engine.configure_frequency_grid((engine.ROOT / "src/zoneSample.inc").read_text(), args.frequency_groups)
    groups = engine.grid_counts(grid)["frequency_groups"]
    if args.build_dir is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        work = BUILD_ROOT / f"{args.model}_{groups}g_{stamp}"
    else:
        work = Path(args.build_dir).expanduser()
        if not work.is_absolute():
            work = engine.ROOT / work
        work = work.resolve()
        if any(c.isspace() for c in str(work)):
            raise ValueError("build_dir cannot contain whitespace")
    if work.exists():
        raise ValueError("build_dir already exists; choose a new directory or reuse it with run_stella.py")
    args.work_dir = work
    audit = inspect_inputs(stem)
    if dat_record(engine.ROOT / "run/eve/sn2.eve", "expfac") != [1.0,1.0,1.0,1.0]:
        raise ValueError("FLASH continuation expects expfac, velofac, rhofac, xnifac = 1 in run/eve/sn2.eve")
    if args.opacity_skip > audit["zones"]:
        raise ValueError("opacity_skip cannot exceed the zone count")
    target = args.end_time_seconds if args.end_time_seconds is not None else audit["requested_end_seconds"]
    if target <= audit["hyd_start_seconds"]:
        raise ValueError("stopping age must exceed the FLASH-X start time")
    args.opacity_time_bounds = opacity_epochs(audit["hyd_start_seconds"], target)
    if args.launcher not in ("auto", "srun", "mpirun"):
        raise ValueError("launcher must be auto, srun, or mpirun")
    launcher = args.launcher
    if launcher == "auto":
        launcher = "srun" if os.environ.get("SLURM_JOB_ID") else "mpirun"
    if args.mpi_command:
        if "{ranks}" not in args.mpi_command or "{exe}" not in args.mpi_command:
            raise ValueError("mpi_command needs both {ranks} and {exe} placeholders")
        args.mpi_argv = [x.format(ranks=6, exe="./xinsh.exe") for x in shlex.split(args.mpi_command)]
    else:
        args.mpi_argv = [launcher,"-n","6","./xinsh.exe"]
    if launcher == "srun" and not args.mpi_command and int(os.environ.get("SLURM_NTASKS","6")) < 6:
        raise ValueError("opacity generation needs six MPI tasks")
    for executable in ("make", args.cc, args.fc, args.mpifc, args.mpi_argv[0]):
        if not shutil.which(executable):
            raise ValueError(f"Required executable not found: {executable}; load the GNU/MPI modules first")
    return Run(args,work,environment(),audit,target,groups)


def generate_opacity_tables(run):
    """Generate six opacity epochs and check that all files exist."""
    engine.opacity(run.args,run.work,run.env)


def finish_build(run):
    """Mark successful initialization, compilation, and table generation."""
    engine.check_tables(run.args,run.work)
    marker={"model":run.args.model,"frequency_groups":run.frequency_groups,
            "opacity_time_bounds_days":run.args.opacity_time_bounds}
    (run.work / "build_complete.json").write_text(json.dumps(marker,indent=2)+"\n")
    # Publish only completed builds. A failed build leaves the previous selection intact.
    selection = {"build_dir": str(run.work), **marker}
    BUILD_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=BUILD_ROOT, prefix="latest_", delete=False) as stream:
        json.dump(selection, stream, indent=2)
        stream.write("\n")
        temporary = Path(stream.name)
    os.replace(temporary, BUILD_ROOT / "latest.json")
    print(f"Build complete: {run.work}\nSelected as latest build. Ready for python3 run_stella.py",flush=True)


def load_prepared_run(settings):
    """Load a completed build; never compile, run Eve, or regenerate tables."""
    args = SimpleNamespace(**settings)
    args.end_time_seconds = stopping_seconds(args)
    for name in ("max_steps","max_seconds"):
        positive(name,getattr(args,name),optional=True,integer=(name=="max_steps"))
    positive("small_dt",args.small_dt)
    positive("small_dt_steps",args.small_dt_steps,integer=True)
    positive("stall_seconds",args.stall_seconds)
    destination=output_path(args.output_dir)
    if destination.exists():
        raise ValueError(f"Refusing to overwrite existing run directory: {destination}; choose a new output_dir")
    if args.build_dir is None:
        selection=BUILD_ROOT / "latest.json"
        if not selection.is_file():
            raise ValueError("No completed build selected; run build_stella.py first")
        work=Path(json.loads(selection.read_text())["build_dir"])
    else:
        work=Path(args.build_dir).expanduser()
        if not work.is_absolute():
            work=engine.ROOT / work
        work=work.resolve()
    args.build_dir=str(work)
    if not (work / "build_complete.json").is_file():
        raise ValueError(f"Build is not marked complete in {work}; finish build_stella.py first")
    setup=json.loads((work / "setup.json").read_text())
    marker=json.loads((work / "build_complete.json").read_text())
    args.model=setup["model"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}",args.model):
        raise ValueError("Invalid model name in prepared setup")
    args.no_decay=setup["no_decay"]
    args.opacity_time_bounds=setup["opacity_time_bounds_days"]
    grid=engine.grid_counts((work / "src/zone.inc").read_text())
    groups=grid["frequency_groups"]
    if marker["model"]!=args.model or marker["frequency_groups"]!=groups or setup["frequency_groups"]!=groups:
        raise ValueError("Prepared grid/model differs from the completed build; rebuild in a fresh folder")
    if marker["opacity_time_bounds_days"]!=args.opacity_time_bounds:
        raise ValueError("Opacity coverage differs from the completed build")
    for path in (work / "run/strad/xstella6y12m.exe",work / f"run/eve/{args.model}.mod",
                 work / f"run/eve/{args.model}.xni",work / "run/strad/strad.1"):
        if not path.is_file() or path.stat().st_size==0:
            raise ValueError(f"Missing or empty prepared file: {path}")
    engine.check_tables(args,work)
    dat=work / "run/strad" / (args.model+".dat")
    target=args.end_time_seconds if args.end_time_seconds is not None else dat_record(dat,"abs(NSTA)")[3]*86400
    if not math.isfinite(target) or target<=setup["hyd_start_seconds"]:
        raise ValueError("stopping age must exceed the FLASH-X start time")
    if target/86400>args.opacity_time_bounds[1]*(1+1e-12):
        raise ValueError("stopping age exceeds prepared opacity coverage; rebuild with a later end_days")
    audit={"hyd_start_seconds":setup["hyd_start_seconds"],"zones":setup["zones"]}
    return Run(args,destination,environment(),audit,target,groups)


def stage_run_files(run):
    """Copy only runtime inputs; leave all sources, objects, and build logs in the cache."""
    source=Path(run.args.build_dir)
    model=run.args.model
    files=["setup.json", "build_complete.json", "src/zone.inc",
           "run/strad/xstella6y12m.exe", "run/strad/strad.1", f"run/strad/{model}.dat",
           f"run/eve/{model}.mod", f"run/eve/{model}.xni"]
    files += [f"run/vladsf/{model}.{ext}" for ext in ("1","2","3","4","5","6","ab")]
    files += [name for name in ("input_audit.json","build_settings.json") if (source/name).is_file()]
    run.work.mkdir(parents=True,exist_ok=False)
    for name in files:
        target=run.work/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source/name,target)
    # Repair cached builds made with the old, excessively padded filename line.
    engine.write_stella_driver(run.work / "run/strad/strad.1", model)
    for directory in ("logs","res"):
        (run.work/directory).mkdir()


def update_run_controls(run):
    """Change runtime endpoint/step controls, preserving build-time physics."""
    dat=run.work / "run/strad" / (run.args.model+".dat")
    if run.args.end_time_seconds is not None:
        engine.edit_dat(dat,"abs(NSTA)",{3:f"{run.target_seconds/86400:.15e}"})
        engine.extend_output_times(dat,run.target_seconds/86400)
    if run.args.max_steps is not None:
        engine.set_step_limit(dat,run.args.max_steps)
    (run.work / "run_settings.json").write_text(json.dumps(vars(run.args),indent=2,default=str)+"\n")


def print_summary(run,building=False):
    print(f"Model: {run.args.model}\nWork directory: {run.work}\n"
          f"FLASH start: {run.audit['hyd_start_seconds']} s\n"
          f"Requested stop: {run.target_seconds} s\n"
          f"Transport frequency groups: {run.frequency_groups}\n"
          f"Decay: {'disabled' if run.args.no_decay else 'supplied Ni56 profile'}\n"
          f"Opacity ages: {run.args.opacity_time_bounds} days",flush=True)
    if building:
        print(f"Opacity command: {shlex.join(run.args.mpi_argv)}",flush=True)


def entrypoint(main,filename):
    if len(sys.argv)!=1:
        sys.exit(f"Edit SETTINGS in {Path(filename).name}; run it without arguments.")
    try:
        sys.exit(main())
    except (OSError,ValueError,subprocess.CalledProcessError) as error:
        sys.exit(str(error))


def prepare_files(run):
    """1. Copy inputs/sources, select grids, and write the run configuration."""
    engine.prepare_files(run.args, run.work, run.env)
    (run.work / "input_audit.json").write_text(json.dumps(run.audit, indent=2) + "\n")
    (run.work / "build_settings.json").write_text(json.dumps(vars(run.args), indent=2, default=str) + "\n")


def compile_programs(run, stella_target="stella6y12m", opacity_target="inner"):
    """2. Build the selected programs (actual make commands are logged).

    stella6y12m: serial Y12M solver with begradsepOld.trf, tested here.
    inner: MPI opacity generator with opacityInSh.trf (inner-shell terms).
    Eve: evesn2.trf imported-model initializer, not a new explosion model.
    zoneSample.inc: dimensions; Mzon comes from the .hyd header.
    opacitySample.inc: mixed-composition tables, sampled by opacity_skip.
    GNU flags: legacy compatibility, argument mismatch allowance, -O2.
    See tools/run_stella_local.py for the full compiler flags/make calls.
    """
    print(f"Build choices: GNU toolchain; Eve=eve2; hydro={stella_target}; opacity={opacity_target}", flush=True)
    print(f"Grid: zoneSample.inc, {run.audit['zones']} zones, {run.frequency_groups} groups; "
          f"opacitySample.inc, composition stride {run.args.opacity_skip}", flush=True)
    engine.compile_programs(run.args, run.work, run.env,
                            stella_target=stella_target, opacity_target=opacity_target)


def initialize_model(run):
    """3. Run Eve to create the binary model and Ni profile."""
    engine.initialize_model(run.args, run.work, run.env)


def run_hydrodynamics(run):
    """5. Run serial hydro, monitor progress, and check endpoint completion."""
    result = engine.evolve(run.args, run.work, run.env)
    dat = run.work / "run/strad" / (run.args.model + ".dat")
    target = dat_record(dat, "abs(NSTA)")[3] * 86400
    maximum = int(dat_record(dat, "NSTMAX")[0])
    # BEGIN adds the saved step and rounds the budget to a checkpoint batch.
    maximum += run.audit.get("restart_step", 0)
    batch = int(dat_record(dat, "NSTMAX")[4])
    maximum = ((maximum + batch - 1) // batch) * batch
    log = (run.work / "logs/stella.log").read_text(errors="replace")
    fatal = bool(re.search(r"Fortran runtime error|H=HMIN: KFLAG=|STRUCTURALLY singular|SIGSEGV", log))
    last = result["last_progress"]
    completed = bool(result["exit_code"] == 0 and not fatal and last and last[1] >= target * (1 - 1e-10))
    result.update(completed=completed, requested_end_seconds=target)
    if fatal:
        result["reason"] = "solver_failure"
    elif completed:
        result["reason"] = "requested_end_time_reached"
    elif result["reason"] == "process_exit" and last and last[0] >= maximum:
        result["reason"] = "step_limit_reached"
    (run.work / "run_status.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"{'Completed' if completed else 'Stopped before the requested end'}: {result['reason']}\n"
          f"Status: {run.work / 'run_status.json'}", flush=True)
    return 0 if completed else 2


