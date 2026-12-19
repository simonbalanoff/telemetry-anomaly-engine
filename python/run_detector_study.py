"""Replay and compare detectors on the annotation-qualified Mission2 groups."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from run_group_pilot import run

GROUPS = (5, 9, 10, 11, 12, 14, 27, 31)


def replay(source, group, root):
    output = root / str(group)
    try:
        run(source, group, output, singleton=True)
    except ValueError as error:
        (output / "failure.json").write_text(json.dumps({"error": str(error)}) + "\n")
        print(group, error, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/ESA-Mission2"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = [
            pool.submit(replay, args.source, group, args.output) for group in GROUPS
        ]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
