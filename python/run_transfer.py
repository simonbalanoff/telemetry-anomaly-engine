"""Development and locked external replay. Run from repository root."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import zipfile
import numpy as np
import pandas as pd
from dataset import sha256
from evaluate_detectors import measure
from matched_capture import fill_packets
from persistent_detector import complete_windows
from qualify_opssat import CUTOFF, read_segments, fit_channel
from retention.codec import Sample, decode_packet
from retention.native_model import causal_capture_scores
from retention.randomized import RandomizedRecorder
from retention.recorder import RecorderConfig
from run_replacement import receiver_scores, calibrate
from transfer_data import ROOT, STUDY, audit, signal
from transfer_policies import policies

CAPS = (256, 512, 1024)
SEEDS = (0, 1, 2)
LOCK = Path("protocols/transfer.lock.json")
PLAN = Path("protocols/transfer.md")


def fingerprint():
    files = [PLAN, STUDY / "qualification.json", STUDY / "development.json.gz"]
    files.extend(sorted(Path("python").glob("*.py")))
    files.extend(sorted(Path("python/retention").glob("*.py")))
    return {str(p): sha256(p) for p in files}


def replay(t, x, diff, cfg, sigma, development):
    arms = policies(cfg, sigma, development)
    pools = {s: RandomizedRecorder("reservoir", cfg, s) for s in SEEDS}
    bins = t // cfg.epoch_us
    edges = np.r_[0, np.flatnonzero(np.diff(bins)) + 1, len(t)]
    stats = {
        (s, k): dict(mask=np.zeros(len(t), bool), digest=hashlib.sha256(), base=0)
        for s in SEEDS
        for k in [*arms, "reservoir"]
    }
    cost = 0
    for left, right in zip(edges[:-1], edges[1:]):
        for i in range(left, right):
            sample = Sample(int(t[i]), (float(x[i, 0]),), True)
            for arm in arms.values():
                arm.observe(sample, diff[i])
            for pool in pools.values():
                pool.observe(sample)
        base = {k: r.finish() for k, r in arms.items()}
        count = min(cfg.raw_capacity, int(right - left))
        cost += 34 + 20 * count
        for s, pool in pools.items():
            packets = dict(base, reservoir=pool.finish())
            for name, packet in fill_packets(packets, s):
                raw = packet.encode()
                decoded = decode_packet(raw)
                stamps = [r.sample.timestamp_us for r in decoded.records]
                idx = np.searchsorted(t, stamps)
                if (
                    len(raw) != 34 + 20 * count
                    or len(raw) > cfg.budget_bytes
                    or decoded.start_us != int(bins[left]) * cfg.epoch_us
                    or len(set(stamps)) != count
                    or idx.min() < left
                    or idx.max() >= right
                    or not np.array_equal(t[idx], stamps)
                    or not np.array_equal(
                        x[idx, 0], [r.sample.values[0] for r in decoded.records]
                    )
                ):
                    raise ValueError("Packet budget, identity or source mismatch")
                row = stats[s, name]
                row["mask"][idx] = True
                row["digest"].update(raw)
                row["base"] += len(packets[name].records)
    return stats, cost


def external(k, info):
    with zipfile.ZipFile(ROOT / "data.zip") as z:
        train = signal(z, "train", k)
        x = signal(z, "test", k)
    if not np.isfinite(x).all() or len(x) != info["test"]:
        raise ValueError(k)

    # Twelve synthetic seconds per index, exactly 300 observations per packet.
    def frame(v):
        return pd.DataFrame(
            dict(value=v, us=np.arange(len(v)) * 12_000_000, anomaly=0, segment=-1)
        )

    test = frame(x)
    for i, (a, b) in enumerate(info["intervals"]):
        test.loc[a:b, ["anomaly", "segment"]] = [1, i]
    return frame(train), test


def run(job):
    mission, k, source = job
    dev = mission == "OPS"
    if dev:
        train = source[source.us < CUTOFF]
        test = source[source.us >= CUTOFF].reset_index(drop=True)
    else:
        train, test = external(k, source)
    with TemporaryDirectory() as tmp:
        model, trigger = fit_channel(train, Path(tmp))
    limits, _ = calibrate(train, model)
    t = test.us.to_numpy()
    x = test.value.to_numpy()[:, None]
    diff = causal_capture_scores(t, x, model.sigma)
    scores = receiver_scores(t, x, model)
    cases = [
        SimpleNamespace(
            event_id=str(s), start_us=int(g.us.iloc[0]), indices=g.index.to_numpy()
        )
        for s, g in test[test.anomaly == 1].groupby("segment")
    ]
    normal = test.anomaly.to_numpy() == 0

    def evaluate(mask):
        support = {w: complete_windows(mask, w) for w in (1, 2, 5)}
        outcomes = {}
        for name, (v, w) in scores.items():
            valid = support[w] & np.isfinite(v)
            m = measure(t, cases, normal, valid, v > limits[name])
            outcomes[name] = dict(
                hits=sorted(m["first_hit_delay_us"]),
                available=int(valid.sum()),
                episodes=m["normal_episodes"],
                normal=m["normal_scorable"],
                positive=m["normal_positive"],
            )
        return outcomes

    record = dict(
        mission=mission,
        channel=k,
        n=len(t),
        events=len(cases),
        trigger=trigger,
        model=model.to_dict(),
        limits=limits,
        full=evaluate(np.ones(len(t), bool)),
        runs=[],
    )
    for cap in CAPS:
        cfg = RecorderConfig(
            channels=1, binary64=True, budget_bytes=cap, threshold=trigger
        )
        stats, cost = replay(t, x, diff, cfg, model.sigma, dev)
        for (s, name), row in stats.items():
            record["runs"].append(
                dict(
                    cap=cap,
                    seed=s,
                    policy=name,
                    bytes=cost,
                    raw=row["base"],
                    filled=int(row["mask"].sum()),
                    digest=row["digest"].hexdigest(),
                    scores=evaluate(row["mask"]),
                )
            )
    print(mission, k, flush=True)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["development", "freeze", "validation"])
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.mode == "development":
        df = read_segments(Path("data/opssat-ad/segments.csv"))
        jobs = [
            ("OPS", k, rows)
            for k, rows in df.groupby("channel")
            if rows.evaluation.any()
        ]
    else:
        manifest = audit()
        if manifest != json.loads((STUDY / "qualification.json").read_text()):
            raise ValueError("Qualification changed")
        lock = json.dumps(fingerprint(), indent=2) + "\n"
        if args.mode == "freeze":
            with LOCK.open("x") as f:
                f.write(lock)
            print(sha256(LOCK))
            return
        if LOCK.read_text() != lock:
            raise ValueError("Frozen inputs changed")
        jobs = [
            (v["mission"], k, v)
            for k, v in manifest["channels"].items()
            if v["status"] == "eligible"
        ]
    output = args.output or STUDY / (args.mode + ".json.gz")
    if output.exists():
        raise FileExistsError(output)
    with ProcessPoolExecutor(args.workers) as pool:
        records = list(pool.map(run, jobs))
    with output.open("xb") as f:
        f.write(
            gzip.compress(
                json.dumps(records, allow_nan=False, separators=(",", ":")).encode(),
                mtime=0,
            )
        )


if __name__ == "__main__":
    main()
