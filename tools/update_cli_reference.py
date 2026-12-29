#!/usr/bin/env python3
"""Regenerate the Markdown option reference from run_stella.parser()."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run_stella  # noqa: E402

NOTES = {
    "launcher": "MPI launcher for opacity generation; auto selects srun inside Slurm, mpirun otherwise.",
    "cc": "C compiler used to build Trefor.",
    "small_dt_steps": "Consecutive accepted timesteps below --small-dt before the monitor stops.",
    "stall_seconds": "Wall seconds without a newly accepted step before the monitor stops.",
    "stage": "all runs the complete pipeline; prepare builds and initializes; opacity generates tables; run evolves a prepared model.",
}


def render():
    parser = run_stella.parser()
    parser.prog = "run_stella.py"
    rows = []
    for action in parser._actions:
        spelling = ", ".join(action.option_strings) or action.dest
        default = action.default
        if isinstance(action, argparse._HelpAction):
            default = "—"
        elif not action.option_strings:
            default = "required"
        elif default is None:
            default = "unset"
        description = action.help or NOTES.get(action.dest, "")
        if action.choices:
            description += " Choices: " + ", ".join(map(str, action.choices)) + "."
        rows.append("| `" + spelling + "` | `" + str(default) + "` | "
                    + description.replace("&", "&amp;").replace("<", "&lt;")
                    .replace(">", "&gt;").replace("|", "\\|").replace("\n", " ") + " |")
    return """# Command-line reference

[Guide contents](../USER_GUIDE.md) · [Input reference](INPUTS_AND_CONFIGURATION.md)

This option table and help text are generated from the current top-level
runner. Regenerate with `python3 tools/update_cli_reference.py`; check for
drift with `python3 tools/update_cli_reference.py --check`.

## Options

| Argument | Default | Meaning |
| --- | --- | --- |
""" + "\n".join(rows) + """

`--days` and `--end-time-seconds` are mutually exclusive and specify absolute
physical age. Without either, the copied input's `TcurB` is used. Endpoint
must exceed snapshot age for preparation. Numeric overrides must be positive
and finite. `--opacity-skip` must not exceed the zone count.

The model stem must contain at most 40 letters, digits, underscores, or hyphens.
The work path must have no whitespace. Preparation requires a fresh directory;
later stages require `--work-dir`. Tables and metadata from preparation remain
authoritative. Changing composition/radioactivity or extending beyond prepared
opacity coverage requires a fresh setup.

The MPI command runs six opacity workers, with placeholders substituted as
individual command arguments. It is not evaluated by a shell. Hydrodynamics
uses a single process. See the [cluster guide](../../CLUSTER_RUN_GUIDE.md)
for allocation and compiler-module examples.

There is currently no `--gray`, `--frequency-groups`, or automatic restart
option. Frequency dimensions are compile-time controls; see the
[physics chapter](PHYSICS_AND_NUMERICS.md). The older local helper has a
different CLI and diagnostic defaults; the table here describes
`run_stella.py` only.

## Exact help text

```text
""" + parser.format_help().rstrip() + "\n```\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "docs/reference/CLI_OPTIONS.md"
    expected = render()
    if args.check:
        if not path.exists() or path.read_text() != expected:
            parser.exit(1, "CLI reference is out of date; regenerate it.\n")
        print("CLI reference matches the parser.")
    else:
        path.write_text(expected)
        print(path)


if __name__ == "__main__":
    main()
