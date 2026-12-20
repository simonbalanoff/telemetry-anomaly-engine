"""Audit Telemanom without reading the test signals. Only NPY headers are needed."""

import ast
import csv
import json
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
from dataset import sha256

ROOT = Path("data/telemanom")
STUDY = Path("docs/results/transfer")
SOURCES = {
    "data.zip": "6084d3ee3906381f2c98aa3773b6b2d77c82413503faa78f962196582e873733",
    "labels.csv": "057ce2d6c8875982bf4e5404aefea14efdcbce413d80826d2b737c95b59b7539",
}


def signal(z, split, k):
    with z.open(f"data/data/{split}/{k}.npy") as f:
        return np.load(f, allow_pickle=False)[:, 0].copy()


def audit():
    for name, digest in SOURCES.items():
        if sha256(ROOT / name) != digest:
            raise ValueError(name)
    with (ROOT / "labels.csv").open() as f:
        rows = list(csv.DictReader(f))
    counts = Counter(row["chan_id"] for row in rows)
    channels = {}
    with zipfile.ZipFile(ROOT / "data.zip") as z:
        for row in rows:
            k = row["chan_id"]
            train = signal(z, "train", k)
            with z.open(f"data/data/test/{k}.npy") as f:
                if np.lib.format.read_magic(f) != (1, 0):
                    raise ValueError(k)
                shape, _, dtype = np.lib.format.read_array_header_1_0(f)
            n = int(row["num_values"])
            intervals = sorted(ast.literal_eval(row["anomaly_sequences"]))
            if (
                shape[0] != n
                or dtype != np.float64
                or not np.isfinite(train).all()
                or not all(0 <= a <= b < n for a, b in intervals)
            ):
                raise ValueError(k)
            reason = "eligible"
            if counts[k] != 1:
                reason = "duplicate labels"
                intervals = []
            elif np.ptp(train) == 0:
                reason = "constant training"
            channels[k] = dict(
                mission=row["spacecraft"],
                training=len(train),
                test=n,
                intervals=intervals,
                status=reason,
            )
    return dict(sources=SOURCES, channels=channels)


if __name__ == "__main__":
    STUDY.mkdir(parents=True, exist_ok=True)
    manifest = audit()
    (STUDY / "qualification.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(Counter((v["mission"], v["status"]) for v in manifest["channels"].values()))
