"""Post-hoc check for long runs of identical observed vectors on Mission2."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import numpy as np

from dataset import sha256
from evaluate_detectors import measure, summarize
from prepare_mission2_bundle import TRAIN_END, EVAL_END, selected_annotations
from retention.forecast import ForecastReceiver, pair_evidence
from retention.native_model import annotation_mask
from retention.partitioned_events import partition_rows, build_partition_cases
from retention.recorder import RecorderConfig
from run_group_pilot import decode, load_group

MAX_GAP = 3_600_000_000


def run_age(times, values, clean):
    """Elapsed microseconds since the first identical observation in the run."""
    if not len(times):
        return np.zeros(0, dtype=np.int64)
    reset = ~clean.copy()
    reset[0] = True
    reset[1:] |= ~clean[:-1] | (np.diff(times) > MAX_GAP)
    for column in values.T:
        reset[1:] |= column[1:] != column[:-1]
    return times - np.maximum.accumulate(np.where(reset, times, 0))


def evaluate(source, root, group, reference):
    names, times, values, hashes = load_group(source, int(group))
    if hashes != reference["source_sha256"] or names != reference["channels"]:
        raise ValueError("Source changed")
    rows = selected_annotations(source, names)
    split = np.searchsorted(times, TRAIN_END)
    clean = ~annotation_mask(times[:split], partition_rows(rows, 0, TRAIN_END))
    limit = int(run_age(times[:split], values[:split], clean).max())
    times, values = times[split:], values[split:]
    cases, _, normal = build_partition_cases(
        times,
        partition_rows(rows, TRAIN_END, EVAL_END),
        TRAIN_END,
        EVAL_END,
        300_000_000,
    )
    eligible = [c for c in cases if not c.censored and len(c.indices)]
    config = RecorderConfig(**reference["config"])

    report = root / group / "report.json"
    if sha256(report) != reference["replay_report_sha256"]:
        raise ValueError("Model changed")
    pilot = json.loads(report.read_text())
    forecast = ForecastReceiver(
        **{
            k: np.array(v) if isinstance(v, list) else v
            for k, v in pilot["forecast"].items()
        }
    )
    scores = forecast.scores(times, values)
    policies = {}
    for policy in ("full", "calibrated_paired", "calibrated_singleton"):
        arm = reference["policies"][policy]
        if policy == "full":
            kept = np.ones(len(times), dtype=bool)
        else:
            path = root / group / f"{policy}.bin"
            if sha256(path) != arm["sha256"]:
                raise ValueError("Packet stream changed")
            kept = decode(path, times, values, config)
        ages = run_age(times[kept], values[kept], np.ones(kept.sum(), dtype=bool))
        flat = np.zeros(len(times), dtype=bool)
        flat[kept] = ages > limit
        ar = arm["detectors"]["ar1"]
        positive = pair_evidence(kept, scores > forecast.threshold)
        if int((normal & positive).sum()) != ar["normal_positive"]:
            raise ValueError("AR(1) mismatch")
        policies[policy] = dict(
            bytes=arm["bytes"],
            detectors={
                "flat": measure(times, eligible, normal, kept, flat),
                "either": measure(times, eligible, normal, kept, flat | positive),
            },
        )
    return dict(
        eligible=reference["eligible"], max_training_span_us=limit, policies=policies
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/ESA-Mission2"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    path = args.root / "detectors.json"
    baseline = json.loads(path.read_text())
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = {
            g: pool.submit(evaluate, args.source, args.root, g, row)
            for g, row in baseline["groups"].items()
            if "error" not in row
        }
        groups = {g: job.result() for g, job in jobs.items()}
    result = dict(
        baseline_sha256=sha256(path),
        max_gap_us=MAX_GAP,
        groups=groups,
        summary=summarize(groups),
    )
    with (args.root / "flatlines.json").open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
