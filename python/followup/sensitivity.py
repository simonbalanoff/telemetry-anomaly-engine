"""Recalculate paired estimates, influence and completion sensitivity from batch scores."""

import math
import numpy as np
import pandas as pd
from followup.independent import OUT, ROOT


def estimates(frame):
    delta = frame.hybrid - frame.snapshots
    n = len(delta)
    wins = int((delta > 1e-12).sum())
    losses = int((delta < -1e-12).sum())
    m = wins + losses
    p = min(1.0, 2 * sum(math.comb(m, i) for i in range(min(wins, losses) + 1)) / 2**m)
    idx = np.random.default_rng(20261219).integers(0, n, size=(20000, n))
    lo, hi = np.percentile(delta.to_numpy()[idx].mean(axis=1), [2.5, 97.5])
    return dict(
        n=n,
        hybrid=frame.hybrid.mean(),
        snapshots=frame.snapshots.mean(),
        diff=delta.mean(),
        low=lo,
        high=hi,
        wins=wins,
        losses=losses,
        ties=n - m,
        p=p,
        median=delta.median(),
    )


def run():
    df = pd.read_csv(OUT / "scores.csv.gz")
    primary = df[df.seed.isin([0, 1, 2])]
    paired = (
        primary.groupby(["mission", "channel", "policy"], sort=False)
        .score.mean()
        .unstack()
        .dropna()
    )
    # Keep the original channel ordering for the fixed Monte Carlo resamples.
    order = primary.channel.drop_duplicates().tolist()
    paired = paired.iloc[np.argsort([order.index(k) for m, k in paired.index])]
    estimates_by_mission = []
    for name in ("pooled", "SMAP", "MSL"):
        values = estimates(paired if name == "pooled" else paired.loc[name])
        ref = (
            pd.read_csv(ROOT / "transfer/paired.csv")
            .query("mission==@name and cap==1024 and comparator=='snapshots'")
            .iloc[0]
        )
        for key, old in [
            ("hybrid", "hybrid"),
            ("snapshots", "baseline"),
            ("diff", "difference"),
            ("p", "sign_p"),
            ("low", "low"),
            ("high", "high"),
        ]:
            np.testing.assert_allclose(values[key], ref[old], atol=1e-8)
        estimates_by_mission.append(dict(cohort=name, **values))
    summary = pd.DataFrame(estimates_by_mission)
    summary.to_csv(OUT / "cohorts.csv", index=False)
    loo = pd.DataFrame(
        [
            dict(mission=m, omitted=k, **estimates(paired.drop(index=[(m, k)])))
            for m, k in paired.index
        ]
    )
    loo.to_csv(OUT / "leave_one_out.csv", index=False)
    seed = df.groupby(["seed", "policy"]).score.mean().unstack()
    seed["difference"] = seed.hybrid - seed.snapshots
    seed.to_csv(OUT / "completion.csv")
    ties = paired[np.isclose(paired.hybrid, paired.snapshots)].index.get_level_values(1)
    changed = (
        primary[(primary.policy == "hybrid") & primary.channel.isin(ties)]
        .groupby("channel")
        .changed_label.max()
        .sum()
    )
    alarm = (
        primary.query("policy=='hybrid'")
        .groupby("seed")[
            ["full_episodes", "sparse_episodes", "full_positives", "sparse_positives"]
        ]
        .sum()
    )
    assert (
        len(ties) == 46
        and changed == 28
        and (alarm.values == [156, 403, 21350, 2618]).all()
    )
    ep = pd.read_csv(OUT / "episodes.csv.gz")
    group = (
        ep.groupby(["policy", "gap", "detector", "seed"])
        .sum(numeric_only=True)
        .groupby(["policy", "gap", "detector"])
        .mean()
    )
    group.to_csv(OUT / "grouping.csv")
    print(summary.to_string(index=False))
    print(loo.loc[[loo["diff"].idxmin(), loo["diff"].idxmax()]].to_string(index=False))
    print("positive intervals", sum(loo.low > 0), "sign p<.05", sum(loo.p < 0.05))
    print(seed.loc[-1], seed.loc[0:].agg(["mean", "min", "max"]))
    print(group.loc["hybrid"].to_string())


if __name__ == "__main__":
    run()
