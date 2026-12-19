"""Generate evidence retention ratios from the complete decoded matched replay."""

import argparse
import csv
import json
from pathlib import Path


def retention(full, arm):
    recoverable = set(full["first_hit_delay_us"])
    hits = set(arm["first_hit_delay_us"])
    if not hits <= recoverable:
        raise ValueError("Retained hit absent from full archive")
    return dict(
        recoverable=len(recoverable),
        retained=len(hits),
        retention_fraction=len(hits) / len(recoverable) if recoverable else None,
    )


def rows(reports):
    for report in reports:
        ref = report["results"]["full"]
        for name, result in report["results"].items():
            if name == "full":
                continue
            for detector in ("ar1", "pca"):
                yield dict(
                    group=report["group"],
                    seed=report["seed"],
                    cap=report["config"]["budget_bytes"],
                    encoded_bytes=report["costs"]["bytes_per_policy"],
                    policy=name,
                    detector=detector,
                    eligible=len(report["eligible"]),
                    **retention(ref[detector], result[detector]),
                    unannotated_episodes=result[detector]["normal_episodes"],
                    unannotated_scorable=result[detector]["normal_scorable"],
                    retained_pairs=result["pairs"]
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    table = list(rows(json.loads(args.report.read_text())))
    with args.output.open("x", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=table[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
