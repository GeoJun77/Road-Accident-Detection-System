"""Run the pipeline stages in order and stop at the first one that fails.

    python pipeline/run_all.py                  # every stage, 01 -> 08
    python pipeline/run_all.py --from 04        # resume from a stage (04, 04b, 06b, ...)
    python pipeline/run_all.py --only 06 06b    # just these stages
    python pipeline/run_all.py --list           # show the stages and exit

Each stage is a numbered script in pipeline/ that exits with a non-zero code when its sanity checks
fail, so a wrong result never reaches the next stage.
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def stages() -> list[tuple[str, Path]]:
    """Numbered scripts sorted by stage id: 01, 02, 03, 04, 04b, 05, 06, 06b, 07, 08."""
    found = []
    for path in HERE.glob("[0-9][0-9]*_*.py"):
        stage_id = path.name.split("_", 1)[0]
        found.append((stage_id, path))
    key = lambda s: (int(re.match(r"\d+", s[0]).group()), s[0])
    return sorted(found, key=key)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--from", dest="start", metavar="STAGE", help="first stage to run, e.g. 04 or 06b")
    group.add_argument("--only", nargs="+", metavar="STAGE", help="run only these stages")
    parser.add_argument("--list", action="store_true", help="list the stages and exit")
    args = parser.parse_args()

    all_stages = stages()
    ids = [s for s, _ in all_stages]

    if args.list:
        for stage_id, path in all_stages:
            print(f"  {stage_id:<4} {path.name}")
        return 0

    wanted = args.only or ([] if args.start is None else [args.start])
    unknown = [s for s in wanted if s not in ids]
    if unknown:
        parser.error(f"unknown stage(s) {unknown}; choose from {ids}")

    if args.only:
        todo = [s for s in all_stages if s[0] in args.only]
    elif args.start:
        todo = all_stages[ids.index(args.start):]
    else:
        todo = all_stages

    t_total = time.perf_counter()
    for n, (stage_id, path) in enumerate(todo, 1):
        print(f"\n=== [{n}/{len(todo)}] {path.name} ===", flush=True)
        t0 = time.perf_counter()
        code = subprocess.call([sys.executable, str(path)], cwd=ROOT)
        took = time.perf_counter() - t0
        if code != 0:
            print(f"\n{path.name} FAILED (exit code {code}) after {took:.0f} s.")
            print(f"Fix it, then resume with:  python pipeline/run_all.py --from {stage_id}")
            return code
        print(f"--- {path.name} done in {took:.0f} s", flush=True)

    print(f"\nAll {len(todo)} stage(s) passed in {time.perf_counter() - t_total:.0f} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
