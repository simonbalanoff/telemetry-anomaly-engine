"""Post-freeze descriptive analyses. Run as python -m followup.study."""

from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd

from followup.fast import FastRecorder
from transfer_policies import WindowPolicy
from transfer_data import audit, STUDY
from run_transfer import external, SEEDS, LOCK, fingerprint
from report_transfer import channel_scores
from retention.codec import Sample, decode_packet
from retention.randomized import RandomizedRecorder
from retention.recorder import RecorderConfig
from retention.forecast import fit_forecast
from retention.native_model import causal_capture_scores
from run_group_pilot import training_threshold
from run_replacement import calibrate, receiver_scores
from matched_capture import fill_packets
from persistent_detector import complete_windows

OUT = Path("docs/results/followup")


def fragments(full, selected, gap):
    """Each selected episode belongs to exactly one full-stream episode."""
    if not np.isin(selected, full).all():
        raise ValueError("Unexpected alarm")

    def starts(x):
        return (
            np.flatnonzero(np.r_[True, np.diff(x) > gap])
            if len(x)
            else np.array([], dtype=int)
        )

    initial, retained = starts(full), starts(selected)
    parents = np.searchsorted(full[initial], selected[retained], side="right")
    seen = len(np.unique(parents))
    return dict(
        full=len(initial),
        retained=len(retained),
        lost=len(initial) - seen,
        extra=len(retained) - seen,
    )


def tie_row(rec):
    v = channel_scores(rec, 1024)
    runs = {
        (r["policy"], r["seed"]): r["scores"] for r in rec["runs"] if r["cap"] == 1024
    }
    identical = all(
        runs["hybrid", s][d]["hits"] == runs["snapshots", s][d]["hits"]
        for s in SEEDS
        for d in rec["full"]
    )
    if not v:
        group = "unscorable"
    elif v["hybrid"] > v["snapshots"]:
        group = "win"
    elif v["hybrid"] < v["snapshots"]:
        group = "loss"
    elif v["hybrid"] == 1:
        group = "ceiling"
    elif v["hybrid"] == 0:
        group = "floor"
    else:
        group = "partial"
    return dict(
        channel=rec["channel"],
        mission=rec["mission"],
        group=group,
        same_hits=identical,
        detectors=sum(bool(x["hits"]) for x in rec["full"].values()),
        hybrid=float(v["hybrid"]) if v else None,
        snapshots=float(v["snapshots"]) if v else None,
    )


def capture(t, x, model, threshold, cap):
    cfg = RecorderConfig(
        channels=1, binary64=True, threshold=threshold, budget_bytes=cap
    )
    arms = dict(
        hybrid=FastRecorder(cfg, model.sigma),
        snapshots=WindowPolicy(cfg, model.sigma, fraction=100, tail="none"),
    )
    pools = {s: RandomizedRecorder("reservoir", cfg, s) for s in SEEDS}
    masks = {(name, s): np.zeros(len(t), bool) for name in arms for s in SEEDS}
    hashes = {key: sha256() for key in masks}
    diff = causal_capture_scores(t, x, model.sigma)
    edges = np.r_[0, np.flatnonzero(np.diff(t // cfg.epoch_us)) + 1, len(t)]
    cost = 0
    for a, b in zip(edges[:-1], edges[1:]):
        for i in range(a, b):
            sample = Sample(int(t[i]), (float(x[i, 0]),), True)
            for arm in arms.values():
                arm.observe(sample, diff[i])
            for p in pools.values():
                p.observe(sample)
        base = {k: r.finish() for k, r in arms.items()}
        size = 34 + 20 * min(cfg.raw_capacity, int(b - a))
        cost += size
        for s, pool in pools.items():
            packets = dict(fill_packets(dict(base, reservoir=pool.finish()), s))
            for k in arms:
                raw = packets[k].encode()
                samples = [r.sample for r in decode_packet(raw).records]
                ts = [v.timestamp_us for v in samples]
                idx = np.searchsorted(t, ts)
                if (
                    len(raw) != size
                    or size > cap
                    or len(set(ts)) != len(ts)
                    or idx.min() < a
                    or idx.max() >= b
                    or not np.array_equal(t[idx], ts)
                    or not np.array_equal(x[idx, 0], [v.values[0] for v in samples])
                ):
                    raise ValueError("Unmatched packet")
                masks[k, s][idx] = True
                hashes[k, s].update(raw)
    return masks, {k: h.hexdigest() for k, h in hashes.items()}, cost


def evaluate(k, train, test, scenarios, caps, archive=None):
    normal = train[train.anomaly == 0].value
    params = SimpleNamespace(
        mean=np.array([normal.mean()]),
        sigma=np.array([normal.std()]),
        training_end_us=int(train.us.max()) + 1,
        quantile=0.999,
    )
    # Use the same array reductions as the frozen channel fit.
    clean = normal.to_numpy()[:, None]
    params.mean, params.sigma = clean.mean(axis=0), clean.std(axis=0, ddof=1)
    events = [
        dict(start_us=int(g.us.min()), end_us=int(g.us.max()) + 1)
        for _, g in train[train.anomaly == 1].groupby("segment")
    ]
    t0 = train.us.to_numpy()
    x0 = train.value.to_numpy()[:, None]
    with TemporaryDirectory() as tmp:
        model = fit_forecast(t0, x0, events, params, Path(tmp))
    trigger = training_threshold(t0, x0, events, params)
    limits, _ = calibrate(train, model)
    rows, alarms = [], []
    original = {}
    for scenario in scenarios:
        rng = np.random.default_rng(int(sha256(k.encode()).hexdigest()[:8], 16))
        data = test.copy()
        if scenario == "noise":
            data["value"] += rng.normal(0, 0.05 * params.sigma[0], len(data))
        if scenario == "drop":
            data = data[rng.random(len(data)) >= 0.1]
        if scenario == "half":
            data = data.iloc[::2]
        if scenario == "jitter":
            data["us"] = (
                data.us.iloc[0]
                + np.r_[0, np.cumsum(rng.integers(6, 19, len(data) - 1))] * 1_000_000
            )
        t = data.us.to_numpy()
        x = data.value.to_numpy()[:, None]
        segments = data.segment.to_numpy()
        scores = receiver_scores(t, x, model)
        for cap in caps:
            masks, digests, cost = capture(t, x, model, trigger, cap)
            if archive and scenario == "base":
                for run in archive["runs"]:
                    key = run["policy"], run["seed"]
                    if (
                        run["cap"] == cap
                        and key in masks
                        and (run["digest"] != digests[key] or cost != run["bytes"])
                    ):
                        raise ValueError(f"Changed stream {k} {key}")
            for d, (v, w) in scores.items():
                pos = v > limits[d]
                labeled = segments >= 0
                full = set(segments[pos & labeled])
                if scenario == "base":
                    original[d] = full
                common = original[d] & full
                for (arm, s), mask in masks.items():
                    retained = pos & complete_windows(mask, w)
                    hits = set(segments[retained & labeled])
                    if archive and scenario == "base":
                        ref = next(
                            r
                            for r in archive["runs"]
                            if (r["cap"], r["policy"], r["seed"]) == (cap, arm, s)
                        )
                        if hits != set(
                            map(int, ref["scores"][d]["hits"])
                        ) or full != set(map(int, archive["full"][d]["hits"])):
                            raise ValueError("Changed hit set")
                    rows.append(
                        dict(
                            channel=k,
                            scenario=scenario,
                            cap=cap,
                            detector=d,
                            policy=arm,
                            seed=s,
                            observations=len(t),
                            cost=cost,
                            full=len(full),
                            hits=len(hits),
                            common=len(common),
                            stable_hits=len(hits & common),
                            full_endpoints=int((pos & labeled).sum()),
                            kept_endpoints=int((retained & labeled).sum()),
                            shared_endpoints=int(
                                (
                                    pos
                                    & labeled
                                    & complete_windows(mask, w)
                                    & complete_windows(
                                        masks[
                                            (
                                                "snapshots"
                                                if arm == "hybrid"
                                                else "hybrid"
                                            ),
                                            s,
                                        ],
                                        w,
                                    )
                                ).sum()
                            ),
                            positives_outside=int((pos & ~labeled).sum()),
                            kept_outside=int((retained & ~labeled).sum()),
                        )
                    )
                    if scenario == "base":
                        outside = t[pos & ~labeled]
                        kept = t[retained & ~labeled]
                        for gap in (60, 300, 900):
                            alarms.append(
                                dict(
                                    channel=k,
                                    cap=cap,
                                    detector=d,
                                    policy=arm,
                                    seed=s,
                                    gap=gap,
                                    positive=len(outside),
                                    kept=len(kept),
                                    **fragments(outside, kept, gap * 1_000_000),
                                )
                            )
    return rows, alarms


def job(pair):
    rec, info = pair
    k = rec["channel"]
    return evaluate(
        k, *external(k, info), ["base", "noise", "drop", "half", "jitter"], [1024], rec
    )


def goes():
    def load(name):
        return json.load(gzip.open(OUT / (name + ".json.gz")))

    def us(s):
        return pd.Timestamp(s).value // 1000

    data = pd.DataFrame(
        [
            (us(r["time_tag"]), r["flux"])
            for r in load("xrays")
            if r["energy"] == "0.1-0.8nm" and r["satellite"] == 18
        ],
        columns=["us", "value"],
    )
    if not (np.diff(data.us) > 0).all() or not np.isfinite(data.value).all():
        raise ValueError("Invalid GOES series")
    data["segment"] = -1
    for i, event in enumerate(load("xray-flares")):
        mask = data.us.between(
            us(event["begin_time"]), us(event["end_time"]), inclusive="left"
        )
        if (
            event["satellite"] != 18
            or not mask.any()
            or (data.loc[mask, "segment"] >= 0).any()
        ):
            raise ValueError("Check GOES labels")
        data.loc[mask, "segment"] = i
    data["anomaly"] = (data.segment >= 0).astype(int)
    split = us("2026-12-15T07:00:00Z")
    train, test = data[data.us < split], data[data.us >= split]
    if set(train.segment) & set(test.segment) != {-1}:
        raise ValueError("Crossing event")
    print(
        "GOES train/test",
        len(train),
        len(test),
        train.segment.nunique() - 1,
        test.segment.nunique() - 1,
        flush=True,
    )
    return evaluate("GOES18", train, test, ["base"], [256, 512, 1024])


def save(name, rows):
    df = pd.DataFrame(rows)
    df.to_csv(
        OUT / (name + ".csv.gz"), index=False, compression=dict(method="gzip", mtime=0)
    )
    keys = [k for k in ["scenario", "cap", "policy", "gap", "detector"] if k in df]
    total = df.groupby(keys + ["seed"]).sum(numeric_only=True).groupby(keys).mean()
    total.to_csv(OUT / (name + ".csv"), float_format="%.7g")


if __name__ == "__main__":
    if json.loads(LOCK.read_text()) != fingerprint():
        raise ValueError("Transfer lock changed")
    info = audit()["channels"]
    records = json.load(gzip.open(STUDY / "validation.json.gz"))
    pd.DataFrame(map(tie_row, records)).to_csv(OUT / "ties.csv", index=False)
    with ProcessPoolExecutor(5) as pool:
        result = list(pool.map(job, [(r, info[r["channel"]]) for r in records]))
    save("stress", [row for rows, _ in result for row in rows])
    save("alarms", [row for _, rows in result for row in rows])
    a, b = goes()
    save("goes", a)
    save("goes-alarms", b)
