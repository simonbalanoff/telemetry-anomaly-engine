# Telemetry Anomaly Engine

**A spacecraft recorder can send 49 of its next 300 measurements. Which ones should it keep if the ground team hasn’t chosen a detector yet?**

This Python research project tests how much diagnostic evidence survives a fixed downlink budget. The recorder saves short sequences around sudden changes, samples quieter periods, and uses the remaining space for individual measurements that would be difficult to reconstruct.

[Read the paper](paper/consolidated.pdf) · [Explore the results](docs/results/transfer/README.md) · [Run the example](#try-it) · [Reproduce the study](REPRODUCE.md)

## Results

We compared eight recording policies on 404,406 observations from the SMAP satellite and the Mars Science Laboratory rover. With **1,024 bytes per 300 observations**, the hybrid recorder preserved **83.0%** of recoverable anomaly intervals, averaged across 55 informative channels. Ranked snapshots, the closest competitor, preserved **78.6%**.

[![Mean evidence retention across eight recording policies at 256, 512 and 1,024 bytes. The hybrid scored 75.3%, 78.9% and 83.0%, respectively.](docs/results/transfer/budgets.png)](docs/results/transfer/budgets.pdf)

The hybrid had the highest observed average at all three budgets. **Its advantage over ranked snapshots remains uncertain.** At the primary budget, the difference was +4.4 percentage points, with a 95% paired bootstrap interval from −2.0 to +11.1. The hybrid won on 8 channels, lost on 1 and tied on 46.

### What counts as preserved evidence?

First, run each detector on the full stream. An annotated interval is *recoverable* if the detector flags it. The recorder gets credit only if the decoded packet stream contains every original input needed to reproduce at least one flag in that interval.

The choice of detector changes which measurements matter. At the same 1,024-byte cap, ranking individual points and protecting windows both kept all 48 recoverable forecast intervals. Their results diverged when a detector needed five consecutive measurements.

| Detector | Inputs needed | Point ranking | Hybrid recorder |
| --- | ---: | ---: | ---: |
| Unusual level | 1 | 32 / 35 | 33 / 35 |
| One-step forecast error | 2 | 48 / 48 | 48 / 48 |
| Shift in the local mean | 5 | 19 / 49 | **45 / 49** |
| Persistent forecast error | 5 | 26 / 46 | **38 / 46** |

These are pooled interval counts. The same interval can appear in several rows. The chart averages retention fractions across eligible detectors within each channel, then weights each informative channel equally.

<details>
<summary><strong>Study design, uncertainty and limits</strong></summary>

- **Data.** The [Telemanom replay](docs/results/transfer/README.md) included 42 channels from the Soil Moisture Active Passive satellite and 22 from Mars Science Laboratory. Nine channels had no recoverable interval. All 64 contributed to cost, and 55 contributed to the primary score.
- **Cost.** All eight policies sent the same number of bytes per block. A shared random sample filled unused slots. The evaluation decoded each packet and checked its timestamps and values against the source.
- **Uncertainty.** The [analysis plan](protocols/transfer.md) specified the hybrid versus ranked snapshots at 1,024 bytes. The sign test favored the hybrid among the nine channels that differed, but the interval for the mean included zero. The result fell short of the prespecified criterion.
- **Scope.** The source archive anonymizes timestamps and scales measurements using test-set extrema. The budget applies to blocks of observations. The experiment measures how well existing detector decisions survive selection. It cannot estimate the percentage of physical spacecraft faults detected.

[Per-detector results](docs/results/transfer/validation.csv) · [Paired comparisons](docs/results/transfer/paired.csv) · [Channel sensitivity](docs/results/audit/README.md) · [Evidence audit](paper/audit.md)

</details>

## How the recorder works

The recorder processes samples in time order and finalizes its choices when a block closes. It can replace early candidates with later ones. It never sees evaluation labels or ground detector outputs during selection.

1. **Cover the block.** Divide the block into equal time intervals and keep the first observation in each occupied interval.
2. **Protect context.** Rank seven-sample windows around large changes. Keep whole windows that fit the context budget, counting overlapping timestamps once.
3. **Fill with individual points.** Prefer measurements that deviate most from the straight line between their original neighbors. Transmit the selected observations in time order.

For the study’s 64-bit scalar measurements, the packet uses a 34-byte header and 20 bytes per record, including its timestamp and metadata. A 1,024-byte cap fits 49 records in 1,014 bytes. At this cap the recorder uses four time intervals and protects up to 29 distinct timestamps in windows.

[Recorder source](python/replacement_recorder.py) · [Optimized implementation](python/followup/fast.py) · [Packet format](python/retention/codec.py) · [Algorithm and proofs](paper/recorder.pdf)

## Try it

A signal jumps from 0 to 10 at second 15. Both policies have room for 11 measurements. Run this example from the repository root in a Bash or Zsh terminal with Python 3.12. It uses only the standard library and the code in this repository.

```bash
PYTHONPATH=python python3 - <<'PY'
from matched_capture import LinearErrorRecorder
from replacement_recorder import ReplacementRecorder
from retention.codec import Sample, decode_packet
from retention.recorder import RecorderConfig

config = RecorderConfig(channels=1, binary64=True, budget_bytes=256, threshold=5)
for policy in (LinearErrorRecorder, ReplacementRecorder):
    recorder = policy(config, sigma=[1.0])
    previous = 0.0
    for second in range(30):
        value = 10.0 if second >= 15 else 0.0
        sample = Sample(second * 1_000_000, (value,), True)
        recorder.observe(sample, abs(value - previous))
        previous = value

    packet = recorder.finish().encode()
    kept = [r.sample.timestamp_us // 1_000_000 for r in decode_packet(packet).records]
    print(policy.__name__, len(packet), "bytes", kept)
PY
```

```text
LinearErrorRecorder 254 bytes [1, 2, 3, 4, 5, 6, 7, 8, 9, 14, 15]
ReplacementRecorder 254 bytes [0, 1, 2, 3, 12, 13, 14, 15, 16, 17, 18]
```

Both preserve the transition from second 14 to 15. Only the hybrid keeps **seconds 12–16**, so the ground team can compare the three measurements before the jump with the first two after it.

## Why fewer flags can mean more alarms

Suppose a receiver flags positions 0, 20 and 40. It starts a new alarm episode whenever the gap exceeds 25 positions. All three flags belong to one episode. Drop the middle flag and the two remaining flags now look like separate alarms.

In the external replay, the hybrid kept only **2,618 of 21,350** forecast flags outside annotated intervals. Yet the episode count rose **from 156 to 403**. Nine original episodes disappeared and gaps created 256 extra fragments. Determining which episodes were false alarms would require expert review.

[Alarm analysis](docs/results/followup/README.md) · [Receiver grouping experiment](docs/results/audit/README.md#receiver-side-mitigation) · [Per-channel results](docs/results/audit/episodes.csv.gz)

## Reproduce

The test suite runs without downloading mission archives. From the repository root, create an environment, install NumPy and pandas, and run the checks.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r python/requirements-core.txt
export PYTHONPATH=python
python -m unittest discover -s python/tests
```

| Goal | Start here |
| --- | --- |
| Recreate tables, figures and PDFs | [Reproduction guide](REPRODUCE.md) |
| Replay OPS-SAT, SMAP and Mars Science Laboratory | [Data downloads and replay commands](docs/results/transfer/README.md#reproduce-from-the-repository-root) |
| Check the primary result with a separate implementation | [Batch calculation and sensitivity analysis](docs/results/audit/README.md) |
| Inspect noise, missing samples, timing and CPU costs | [Robustness and performance](docs/results/followup/README.md) |
| Work from a packaged copy with checksums | [Study ZIP](releases/telemetry-study.zip) |

<details>
<summary><strong>Earlier mission studies and development history</strong></summary>

| Study | What it established |
| --- | --- |
| [ESA Mission1](docs/results/native-retention.md) | Removing pre-trigger capture kept all 11 event hits but reduced pre-event context coverage from 64.3% to 1.8%. [Component ablations](docs/results/ablation-retention.md) |
| [ESA Mission2](docs/results/mission2-study.md) | The fixed cohort had no eligible anomalies. A [later exploratory study](docs/results/mission2-detectors.md) covered six distinct events. |
| [Original OPS-SAT comparison](docs/results/opssat.md) | Point ranking preserved forecast evidence for 211 of 212 recoverable segments. The earlier adaptive recorder kept 108. |
| [OPS-SAT redesign](docs/results/replacement/README.md) | Replaying the same data showed the value of protecting neighborhoods for five-sample detectors. This informed the design tested on other missions. |
| [GOES-18](docs/results/followup/README.md#an-additional-timestamped-instrument-series) | A separate replay used published X-ray measurements and solar flares to examine instrument events with real timestamps. |

To replay the early ESA Mission1 studies, prepare the verified bundle using the [data guide](docs/data-pipeline.md). Choose fresh output directories.

```bash
python python/run_retention_pilot.py --output data/results/native-reproduction
python python/run_retention_randomized.py \
  --baseline data/results/native-reproduction \
  --output data/results/randomized-reproduction
python python/run_retention_ablations.py \
  --baseline data/results/native-reproduction \
  --output data/results/ablation-reproduction
```

[Mission2 workflow](docs/benchmark.md) · [Earlier report](paper/draft.pdf) · [Transfer study](paper/transfer.pdf) · [Prior work](docs/recorder-novelty.md)

</details>

---

**Simon Balanoff** · Independent research · [Manuscript source](paper/consolidated.tex) · [Abstract](paper/abstract-phm.pdf) · [References](paper/reference-checks.md)
