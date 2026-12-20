# Does protected context transfer to other telemetry?

[Seven-page paper](../../../paper/transfer.pdf) · [Frozen plan](../../../protocols/transfer.md) · [Local lock](../../../protocols/transfer.lock.json) · [Qualification manifest](qualification.json)

**The hybrid had the highest observed channel average at all three caps. The primary comparison did not establish superiority over ranked snapshots.** At 1,024 bytes, the hybrid scored 83.03% and snapshots scored 78.64%. The 95% paired channel bootstrap interval for the difference was −1.97 to +11.06 percentage points. The exact two-sided sign test gave p = 0.0391 on eight wins and one loss, excluding 46 ties. The plan required both a positive interval and directional consistency.

![Mean per-channel retention percentages at three packet caps](budgets.png)

## What counts as a success?

A labeled interval is recoverable for a given receiver if the full stream has a positive endpoint in it. A recorder gets credit if at least one such decision still has all its original inputs. Compute the fraction separately for each receiver with recoverable intervals, average over three completion seeds and available receivers within channel, then average equally over informative channels. A single-sample level hit and a five-sample shift hit may involve the same interval. The score is conditional on detector coverage.

The [Telemanom release](https://github.com/khundman/telemanom) supplies anonymous indexed series. The publisher used test extrema for scaling. We used column zero, the official train/test partitions and inclusive label intervals. No command features entered the recorder. After excluding 16 constant training targets and a conflicting duplicate label row for P-2, the replay covered 42 SMAP and 22 Mars Science Laboratory channels. Of 83 intervals, 63 had at least one full-stream hit. Nine channels had none and contributed to cost only in the primary analysis. Inter-channel dependence could widen the uncertainty.

| Cohort | Informative / eligible | Hybrid | Snapshots | Difference in points | Wins / losses / ties |
| --- | ---: | ---: | ---: | ---: | ---: |
| SMAP | 35 / 42 | 85.48% | 83.81% | +1.67 | 4 / 1 / 30 |
| MSL | 20 / 22 | 78.75% | 69.58% | +9.17 | 4 / 0 / 16 |
| Pooled | 55 / 64 | 83.03% | 78.64% | +4.39 | 8 / 1 / 46 |

![Channel differences at 1024 bytes](effects.png)

E-8 had a single recoverable level interval. Only snapshots of the two primary policies retained it. This one loss offsets several smaller gains in the mean. A test that counts directions gives them equal weight.

## What the recorder spent

Caps apply per 300 observations per channel, including the last partial block. Synthetic index spacing carries no native timing information. All eight policies spent 350,266, 681,126 and 1,395,666 bytes per seed respectively at 256, 512 and 1,024 bytes. At the largest cap, the hybrid selected 67,433 of 67,439 records before shared completion. Snapshots selected 10,319. The comparison includes how each policy uses remaining capacity.

| Receiver | Recoverable | Hybrid | Snapshots | Linear |
| --- | ---: | ---: | ---: | ---: |
| AR(1) | 48 | 48 | 46.33 | 48 |
| Level | 35 | 33 | 33 | 32 |
| Mean shift | 49 | 45 | 44 | 19 |
| Persistent forecast error | 46 | 38 | 32 | 26 |

Counts at 1,024 bytes are means over seeds. These pooled interval counts have different weights from the channel-level endpoint. The hybrid kept 403 off-label forecast episodes compared with 156 in the full stream. Sparsity can split alarm sequences. Operational false-alarm cost remains unresolved.

## Development evidence

On the reused OPS-SAT split, moving from 30% to 90% context at 1,024 bytes per active channel-hour moved forecast retention from 211 to 180 of 212 and shift retention from 42 to 83 of 90. Three-sample windows kept seven shift hits, five-sample windows kept 40, seven kept 71 and eleven kept 57. Charging overlap once gained five shift and three persistent hits. The original design remained fixed throughout external evaluation.

- [Development summary](development.csv) contains 19 policies including 11 one-factor changes. [Channel archive](development.json.gz) contains individual runs.
- [External summary](validation.csv) contains eight policies. [Channel archive](validation.json.gz) includes per-seed hits, full-stream counts, model parameters and packet digests.
- [Paired contrasts](paired.csv) include all comparisons. Only the pooled 1,024-byte snapshots row is primary. Mission breakdowns, other budgets and alternative comparators are descriptive.
- In the summaries, raw counts records before completion and filled counts records afterward. Costs repeat across detector rows. Add across missions only for a fixed policy, budget and detector. Episodes count off-label positive groups separated by more than 25 indices or 300 seconds on OPS-SAT.

## Reproduce from the repository root

Tested with Python 3.12.2, NumPy 2.5.4, pandas 2.2.3 and Matplotlib 3.11.2. The paper build also uses Tectonic. Recreate the tables and figures directly from the archived results with the following commands.

```sh
python3 python/report_transfer.py
python3 paper/transfer_figures.py
make -C paper transfer
PYTHONPATH=python python3 -m unittest discover -s python/tests
```

For a fresh replay, place the [OPS-SAT segments file](https://zenodo.org/records/15108715) at `data/opssat-ad/segments.csv`. Use the [Kaggle mirror](https://www.kaggle.com/datasets/patrickfleith/nasa-anomaly-detection-dataset-smap-msl) and [Telemanom labels](https://github.com/khundman/telemanom/blob/master/labeled_anomalies.csv). The original source files are excluded from version control. Download only if missing.

```sh
mkdir -p data/telemanom .cache/transfer
curl -fL https://www.kaggle.com/api/v1/datasets/download/patrickfleith/nasa-anomaly-detection-dataset-smap-msl -o data/telemanom/data.zip
curl -fL https://raw.githubusercontent.com/khundman/telemanom/master/labeled_anomalies.csv -o data/telemanom/labels.csv
python3 python/run_transfer.py development --output .cache/transfer/development.json.gz
cmp .cache/transfer/development.json.gz docs/results/transfer/development.json.gz
python3 python/run_transfer.py validation --output .cache/transfer/validation.json.gz
cmp .cache/transfer/validation.json.gz docs/results/transfer/validation.json.gz
```

Use a clean output directory. The validation command audits source hashes, training eligibility and test headers and checks the original lock before accessing test signals. The lock covers the Python source tree at study time, including unrelated scripts. Use this study revision for exact reproduction. The freeze command created the lock once and is unnecessary for replay. Byte equality was verified on the same environment with different worker counts. Other library versions or platforms can change floating-point or compressed bytes.
