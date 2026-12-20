"""Aggregate paired channel outcomes without treating completion seeds as events."""

from collections import defaultdict
import gzip
import json
from math import comb
from fractions import Fraction
import numpy as np
import pandas as pd
from transfer_data import STUDY


def summarize(records):
    rows = []
    for rec in records:
        for run in rec["runs"]:
            for detector, score in run["scores"].items():
                full = rec["full"][detector]
                if not set(score["hits"]) <= set(full["hits"]):
                    raise ValueError("New hit without full evidence")
                rows.append(
                    dict(
                        mission=rec["mission"],
                        channel=rec["channel"],
                        cap=run["cap"],
                        policy=run["policy"],
                        seed=run["seed"],
                        detector=detector,
                        events=rec["events"],
                        recoverable=len(full["hits"]),
                        retained=len(score["hits"]),
                        available=score["available"],
                        full_available=full["available"],
                        episodes=score["episodes"],
                        normal=score["normal"],
                        positive=score["positive"],
                        raw=run["raw"],
                        filled=run["filled"],
                        encoded_bytes=run["bytes"],
                    )
                )
    df = pd.DataFrame(rows)
    keys = ["mission", "cap", "policy", "detector"]
    totals = (
        df.groupby([*keys, "seed"])
        .sum(numeric_only=True)
        .groupby(keys)
        .mean()
        .reset_index()
    )
    if totals.groupby(["mission", "cap"]).encoded_bytes.nunique().max() != 1:
        raise ValueError("Unmatched cost")
    return totals


def channel_scores(rec, cap):
    # Exact fractions keep a tie a tie even when the seed ordering differs.
    values = defaultdict(list)
    for run in rec["runs"]:
        if run["cap"] != cap:
            continue
        for d, full in rec["full"].items():
            if full["hits"]:
                values[run["policy"]].append(
                    Fraction(len(run["scores"][d]["hits"]), len(full["hits"]))
                )
    return {k: sum(v) / len(v) for k, v in values.items()}


def contrast(d):
    d = np.asarray(d, dtype=float)
    wins = int((d > 0).sum())
    losses = int((d < 0).sum())
    n = wins + losses
    p = min(1.0, 2 * sum(comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n)
    rng = np.random.default_rng(20261219)
    boot = rng.choice(d, (20000, len(d))).mean(axis=1)
    lo, hi = np.quantile(boot, [0.025, 0.975])
    return dict(
        channels=len(d),
        wins=wins,
        losses=losses,
        ties=len(d) - n,
        difference=d.mean(),
        low=lo,
        high=hi,
        sign_p=p,
    )


def paired(records):
    rows = []
    for cap in (256, 512, 1024):
        channels = [
            (r["mission"], r["channel"], channel_scores(r, cap)) for r in records
        ]
        for mission in ("SMAP", "MSL", "pooled"):
            cells = [v for m, k, v in channels if v and mission in (m, "pooled")]
            if not cells:
                continue
            for arm in cells[0]:
                if arm == "hybrid":
                    continue
                rows.append(
                    dict(
                        mission=mission,
                        cap=cap,
                        comparator=arm,
                        hybrid=np.mean([float(v["hybrid"]) for v in cells]),
                        baseline=np.mean([float(v[arm]) for v in cells]),
                        **contrast([v["hybrid"] - v[arm] for v in cells])
                    )
                )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    for stage in ("development", "validation"):
        with gzip.open(STUDY / (stage + ".json.gz")) as f:
            records = json.load(f)
        summarize(records).to_csv(
            STUDY / (stage + ".csv"), index=False, float_format="%.8g"
        )
        if stage == "validation":
            comparisons = paired(records)
            comparisons.to_csv(STUDY / "paired.csv", index=False, float_format="%.9g")
            print(
                comparisons.query(
                    "cap == 1024 and comparator == 'snapshots'"
                ).to_string(index=False)
            )
