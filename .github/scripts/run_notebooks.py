"""Run notebooks the way CI does: every code cell except those that need a key.

A cell tagged ``needs-key`` calls the service with a key, or reads what such a
call returned. CI has no key, so those cells are left out and every other code
cell runs in order, in a fresh kernel started in the notebook's own folder. Any
error in a cell that runs fails the run.

    python .github/scripts/run_notebooks.py notebooks/*.ipynb
    python .github/scripts/run_notebooks.py --out executed notebooks/*.ipynb

With a key, --all runs every cell, the tagged ones included.

The script names every cell it ran and every cell it left out, so a green run
says what it covered.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError

TAG = "needs-key"


def needs_key(cell) -> bool:
    return cell.cell_type == "code" and TAG in cell.get("metadata", {}).get("tags", [])


def run(path: Path, out: Path | None, timeout: int, everything: bool = False) -> bool:
    nb = nbformat.read(path, as_version=4)
    left_out = [] if everything else [cell for cell in nb.cells if needs_key(cell)]
    nb.cells = [cell for cell in nb.cells if everything or not needs_key(cell)]
    runs = [cell for cell in nb.cells if cell.cell_type == "code"]

    print(f"== {path}: {len(runs)} code cells to run, {len(left_out)} tagged {TAG!r} left out")
    if not runs:
        # Every cell tagged would be a green run that ran nothing.
        print(f"   nothing to run: every code cell is tagged {TAG!r}", file=sys.stderr)
        return False
    client = NotebookClient(
        nb,
        timeout=timeout,
        kernel_name="python3",
        resources={"metadata": {"path": str(path.parent.resolve())}},
    )
    started = time.monotonic()
    ok = True
    try:
        client.execute()
    except CellExecutionError as error:
        ok = False
        print(error, file=sys.stderr)
    finally:
        for cell in runs:
            failed = any(o.get("output_type") == "error" for o in cell.get("outputs", []))
            state = "error" if failed else ("ran" if cell.get("execution_count") else "not reached")
            print(f"   {state:<11} {cell.get('id')}")
        for cell in left_out:
            print(f"   {'left out':<11} {cell.get('id')}")
        print(f"   {time.monotonic() - started:.0f} s")
        if out is not None:
            out.mkdir(parents=True, exist_ok=True)
            nbformat.write(nb, out / path.name)
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("notebooks", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, help="write each executed notebook here")
    parser.add_argument("--timeout", type=int, default=1800, help="seconds per cell")
    parser.add_argument("--all", action="store_true", help=f"run the cells tagged {TAG!r} too")
    args = parser.parse_args(argv)
    results = [run(path, args.out, args.timeout, args.all) for path in args.notebooks]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
