"""Batch verification from raw arrays. No imports from the original study."""

import ast
import csv
import gzip
import hashlib
import json
import random
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("docs/results")
OUT = ROOT / "audit"
DATA = Path("data/telemanom")
ARMS = ("hybrid", "snapshots")
WIDTH = {"ar1": 2, "level": 1, "persistent": 5, "shift": 5}


def detectors(training, test):
    mean = training.mean()
    sd = training.std(ddof=1)
    z = (training - mean) / sd
    a, b = z[:-1], z[1:]
    # Fit the scalar ridge model by centered covariance.
    beta = np.mean((a - a.mean()) * (b - b.mean())) / (np.var(a) + 0.001)
    intercept = b.mean() - beta * a.mean()
    scale = max(1e-12, np.sqrt(np.mean((b - beta * a - intercept) ** 2)))

    def scores(x):
        std = (x - mean) / sd
        ar = np.abs(std[1:] - (beta * std[:-1] + intercept)) / scale
        w = np.lib.stride_tricks.sliding_window_view(x, 5)
        shift = np.abs(w[:, :3].mean(1) - w[:, 3:].mean(1))
        persistent = np.sort(np.lib.stride_tricks.sliding_window_view(ar, 4), axis=1)[
            :, 2
        ]
        return dict(ar1=ar, level=np.abs(std), persistent=persistent, shift=shift)

    train = scores(training)
    positives = {
        d: np.flatnonzero(v > np.quantile(train[d], 0.999)) + WIDTH[d] - 1
        for d, v in scores(test).items()
    }
    return positives, sd, np.quantile(np.abs(np.diff(training)) / sd, 0.999)


def selection(x, sd, threshold):
    # The primary budget fits 49 records, four strata and 29 protected slots.
    n = len(x)
    coverage = set(np.flatnonzero(np.r_[True, np.diff(np.arange(n) * 4 // 300) != 0]))
    error = np.zeros(n)
    error[1:-1] = np.abs(x[1:-1] - (x[:-2] + 0.5 * (x[2:] - x[:-2]))) / sd
    change = np.r_[0.0, np.abs(np.diff(x)) / sd]
    centers = [i for i in range(3, n - 3) if change[i] > threshold]
    order = sorted(centers, key=lambda i: -(change[i] + error[i]))[:49]
    points = np.argsort(-error[1:-1], kind="stable")[:49] + 1
    results = []
    for quota in (29, 45):
        protected = set()
        for i in order:
            candidate = protected.union(range(i - 3, i + 4))
            if len(candidate) <= quota:
                protected = candidate
        kept = coverage | protected
        if quota == 29:
            for i in points:
                if len(kept) == 49:
                    break
                kept.add(i)
        results.append(kept)
    return results


def complete(n, start, seed):
    epoch = start * 12000000
    rng = random.Random(
        int(hashlib.sha256(f"reservoir:{seed}:{epoch}".encode()).hexdigest(), 16)
    )
    slots = list(range(min(n, 49)))
    for j in range(n):
        i = rng.randrange(j + 1)
        if j >= 49 and i < 49:
            slots[i] = j
    slots.sort()  # Reservoir packet order before shuffling.
    random.Random(f"fill:{seed}:{epoch}").shuffle(slots)
    return slots


def groups(indices, gap):
    if not len(indices):
        return []
    return np.split(indices, np.flatnonzero(np.diff(indices) > gap) + 1)


def workload(indices, labels):
    # Group ALL received positives before looking at labels.
    rows = []
    for gap in (25, 30, 35, 40, 45, 50, 75, 150):
        chunks = groups(indices, gap)
        first = np.array([g[0] for g in chunks], dtype=int)
        touched = [set(labels[g]) - {-1} for g in chunks]
        events = set(labels[indices]) - {-1}
        rows.append(
            dict(
                gap=gap,
                episodes=len(chunks),
                outside_starts=int((labels[first] < 0).sum()),
                touched=len(events),
                first_only=len(set(labels[first]) - {-1}),
                multi_event=sum(len(s) > 1 for s in touched),
                mixed=sum(
                    bool(s) and np.any(labels[g] < 0) for g, s in zip(chunks, touched)
                ),
            )
        )
    return rows


def analyze(rec, x, training, intervals):
    k = rec["channel"]
    labels = np.full(len(x), -1)
    for i, (a, b) in enumerate(intervals):
        labels[a : b + 1] = i
    pos, sd, threshold = detectors(training, x)

    def events(idx):
        return set(labels[idx]) - {-1}

    for d, idx in pos.items():
        if events(idx) != set(map(int, rec["full"][d]["hits"])):
            raise ValueError((k, d, "full"))
    bins = [
        (a, len(x[a : a + 300]), selection(x[a : a + 300], sd, threshold))
        for a in range(0, len(x), 300)
    ]
    expected = {(r["policy"], r["seed"]): r for r in rec["runs"] if r["cap"] == 1024}
    results = []
    alarms = []
    for seed in range(-1, 30):
        masks = np.zeros((2, len(x)), bool)
        for a, n, arms in bins:
            pool = complete(n, a, seed) if seed >= 0 else []
            for j, primary in enumerate(arms):
                keep = set(primary)
                for i in pool:
                    if len(keep) >= 49:
                        break
                    keep.add(i)
                masks[j, a + np.array(list(keep))] = True
        surviving = {}
        for j, arm in enumerate(ARMS):
            ref = expected.get((arm, seed))
            values = []
            outcomes = {}
            for d, idx in pos.items():
                support = np.logical_and.reduce(
                    [masks[j, idx - h] for h in range(WIDTH[d])]
                )
                retained = idx[support]
                surviving[arm, d] = retained
                hits = events(retained)
                if events(idx):
                    values.append(len(hits) / len(events(idx)))
                if ref:
                    original = ref["scores"][d]
                    outside = retained[labels[retained] < 0]
                    if (
                        hits != set(map(int, original["hits"]))
                        or len(outside) != original["positive"]
                        or len(groups(outside, 25)) != original["episodes"]
                    ):
                        raise ValueError((k, arm, seed, d, "retained", hits, original))
                    for row in workload(retained, labels):
                        alarms.append(
                            dict(channel=k, seed=seed, policy=arm, detector=d, **row)
                        )
                if d == "ar1":
                    for name, points in [("full", idx), ("sparse", retained)]:
                        off = points[labels[points] < 0]
                        outcomes[name + "_episodes"] = len(groups(off, 25))
                        outcomes[name + "_positives"] = len(off)
            results.append(
                dict(
                    channel=k,
                    mission=rec["mission"],
                    policy=arm,
                    seed=seed,
                    score=np.mean(values) if values else np.nan,
                    records=int(masks[j].sum()),
                    **outcomes,
                )
            )
        if seed in (0, 1, 2):
            results[-2]["changed"] = any(
                not np.array_equal(surviving["hybrid", d], surviving["snapshots", d])
                for d in pos
            )
            results[-2]["changed_label"] = any(
                not np.array_equal(
                    v[labels[v] >= 0],
                    surviving["snapshots", d][labels[surviving["snapshots", d]] >= 0],
                )
                for d in pos
                for v in [surviving["hybrid", d]]
            )
    return results, alarms


def main():
    OUT.mkdir(exist_ok=True)
    with gzip.open(ROOT / "transfer/validation.json.gz") as f:
        records = json.load(f)
    with (DATA / "labels.csv").open() as f:
        rows = list(csv.DictReader(f))
    counts = Counter(r["chan_id"] for r in rows)
    lookup = {r["chan_id"]: r for r in rows}
    out = []
    alarms = []
    with zipfile.ZipFile(DATA / "data.zip") as z:

        def signal(k, split):
            with z.open(f"data/data/{split}/{k}.npy") as f:
                return np.load(f)[:, 0].copy()

        eligible = {
            k for k in counts if counts[k] == 1 and np.ptp(signal(k, "train")) > 0
        }
        assert eligible == {r["channel"] for r in records} and len(eligible) == 64
        for rec in records:
            k = rec["channel"]
            assert len({r["policy"] for r in rec["runs"]}) == 8
            a, b = analyze(
                rec,
                signal(k, "test"),
                signal(k, "train"),
                sorted(ast.literal_eval(lookup[k]["anomaly_sequences"])),
            )
            out.extend(a)
            alarms.extend(b)
    df = pd.DataFrame(out)
    df.to_csv(
        OUT / "scores.csv.gz", compression=dict(method="gzip", mtime=0), index=False
    )
    pd.DataFrame(alarms).to_csv(
        OUT / "episodes.csv.gz", compression=dict(method="gzip", mtime=0), index=False
    )


if __name__ == "__main__":
    main()
