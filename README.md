# Preserving Fault Evidence under Telemetry Budgets

**[Consolidated research paper](paper/consolidated.pdf)** · [PHM abstract](paper/abstract-phm.pdf) ·
[Evidence audit](paper/audit.md) · [Reproduction guide](REPRODUCE.md)

The [follow-up analysis](docs/results/followup/README.md) explains the
46 channel ties, decomposes alarm fragmentation and reports robustness,
native-time GOES instrument results and performance measurements.
The primary transfer comparison remains inconclusive.

[Independent calculations and sensitivity checks](docs/results/audit/README.md) · [Practice defense](paper/defense.md) · [Reference checks](paper/reference-checks.md)

**Simon Balanoff · Causal telemetry retention**

[Transfer study](paper/transfer.pdf) · [External results and reproduction](docs/results/transfer/README.md) ·
[Frozen analysis plan](protocols/transfer.md)

The hybrid recorder averaged **83.0%** retention against **78.6%** for
ranked snapshots on 55 informative SMAP and MSL channels at 1,024 bytes
per 300 observations. The 95% interval for the difference ranged from
−2.0 to +11.1 percentage points. The study did not establish superiority.

**Earlier technical report v1.2**

[Read the paper](paper/draft.pdf) · [Results](#results) ·
[Reproduce](#reproduce) · [LaTeX source](paper/main.tex)

**Research question**

Can an adaptive telemetry recorder preserve evidence of spacecraft faults under
severe bandwidth constraints, even when the downstream fault detector differs
from the onboard capture trigger?

[Selected recorder and baselines](protocols/matched-design.md) ·
[Equal-cost development results](docs/results/matched-group27.md) ·
[OPS-SAT qualification](docs/datasets/opssat.md) ·
[Frozen independent protocol](protocols/opssat-v1.md)

This project studies a causal recorder that retains original measurements,
pre-trigger context, and background observations under a fixed serialized-byte
budget. Capture decisions use only observations available so far; event labels
are reserved for evaluation.

**Independent OPS-SAT result.** At 1,024 bytes per active channel-hour,
adaptive paired capture preserved forecasting evidence for **108 of 212**
recoverable segments (50.9%). Capped swinging door preserved **13** (6.1%).
The strongest secondary control, local linear interpolation error, preserved
**211** (99.5%) at the same cost. Paired and singleton adaptive capture
retained the same segments.

[Full results and limitations](docs/results/opssat.md) ·
[All 320 comparisons](docs/results/opssat-arms.csv)

![OPS-SAT retention by cost and time within the hour](docs/results/opssat.png)

<a href="paper/draft.pdf"><img src="paper/preview.jpg" alt="First page of the research paper by Simon Balanoff; click to read the PDF" width="320"></a>

## Exploratory follow-up after the frozen study

The [replacement recorder study](docs/results/replacement/README.md) revisits
the same OPS-SAT data. At equal cost, protecting short windows kept 208 of
212 forecast hits and 71 of 90 mean shifts. Ranking individual interpolation
errors kept 211 forecast hits but only three mean shifts. This is a design
tradeoff observed after inspecting the original results. Version 1.2 of the
paper remains the frozen comparison.

[Prior work and novelty assessment](docs/recorder-novelty.md) ·
[Algorithm and proofs](paper/recorder.pdf) ·
[Detector comparison](docs/results/replacement/detectors.pdf) ·
[Machine-readable results](docs/results/replacement/arms.csv)

## Research approach

The recorder combines a bounded pre-trigger buffer, post-trigger capture, and
capacity reserved for background sampling independently of anomaly scores.
Headers, timestamps, record tags, and measurement values all count toward the cap.

The evaluation separates **capture → encoded packets → downstream assessment**.
Detectors are calibrated on eligible training observations and frozen across
policies. Evaluation decodes the packets and checks retained timestamps and values
against the original observations. Forward-filled values never count as raw evidence.

Comparisons include uniform sampling, fixed extrema summaries, threshold-only
capture, reservoir sampling, and randomized-phase sampling. Component ablations
remove pre-trigger capture, post-trigger capture, or background reservation.

## Results

### Mission1 development

The native replay covers **3,248,700 observations from 2008–2010**, with receivers
calibrated on **8,713,221 eligible training observations** from before 2008.
Experiments include four hourly caps, 80 seeded sampling arms, and 16 ablation arms.

At a **1,024-byte cap per active hour**:

| Capture policy | Total encoded MiB | Events with frozen PCA evidence |
| --- | ---: | ---: |
| Uniform sampling | 25.04 | 5 / 11 |
| Reservoir, ten seeds | 25.15 mean | 5.1 / 11 mean; range 4–7 |
| Randomized phase, ten seeds | 24.96 mean | 5.4 / 11 mean; range 4–8 |
| Threshold-only | 0.81 | 10 / 11 |
| Adaptive recorder | 6.30 | 11 / 11 |

All policies share a **cap**, not equal actual expenditure. Fixed summaries are
assessed separately because bucket extrema are not raw observations suitable for
the same PCA receiver. Seed ranges describe sampling variation on the same events,
not confidence intervals for performance on new faults.

![Mission1 receiver-dependent evidence and Mission2 captured temporal input availability; Mission2 has no eligible anomaly events](docs/results/receiver-requirements.svg)

**Event counts miss context loss.** At the same 1,024-byte cap, removing pre-trigger
capture preserves 11/11 PCA evidence but reduces pre-event context coverage from
**64.3% to 1.8%**. Removing background sampling reduces PCA evidence to 10/11 while
using fewer bytes. Removing post-trigger capture barely changes these headline metrics;
its diagnostic benefit has not been demonstrated.

These measurements concern **11 validation events** and do not establish novelty,
physical diagnosis, or cross-mission generalization. The previously examined
Mission1 test split is excluded. Reports include per-event outcomes, positive
normal observations, configurations, and artifact hashes:

[Native study](docs/results/native-retention.md) ·
[Seeded comparisons](docs/results/randomized-retention.md) ·
[Component ablations](docs/results/ablation-retention.md) ·
[Detector mismatch and delivery](docs/results/receiver-mismatch.md) ·
[Temporal evidence](docs/results/temporal-retention.md)

**A different detector can need different evidence.** A 132-arm mismatch study and
separate forecasting receiver show that trigger-disabled background capture retains
4/11 PCA events but 0/11 forecasting events. An exploratory adjacent-pair control
retains 2/11 forecasting events. This exposes a failure mode; it does not establish
generalization or a novel optimal recorder.

## Reproduce

The research pipeline runs entirely in Python with NumPy and pandas. Run the
software checks without mission data using Python 3.12 or compatible:

```bash
python -m pip install -r python/requirements-core.txt
PYTHONPATH=python python -m unittest discover -s python/tests -v
```

<details>
<summary>Replay the mission studies</summary>

Prepare trusted official ESA Mission1 archives and the verified dataset bundle
following the [data guide](docs/data-pipeline.md), then run:

```bash
python python/run_retention_pilot.py --output data/results/native-reproduction
python python/run_retention_randomized.py \
  --baseline data/results/native-reproduction \
  --output data/results/randomized-reproduction
python python/run_retention_ablations.py \
  --baseline data/results/native-reproduction \
  --output data/results/ablation-reproduction
```

Use new output directories. Studies preserve source and implementation hashes,
serialize packet streams, then evaluate decoded evidence. Raw datasets and large
artifacts remain gitignored; small reports and generated manuscript tables are tracked.

</details>

<details>
<summary>Build the paper and README preview</summary>

With Tectonic and a thumbnail renderer installed, run:

```bash
make -C paper preview
```

See the [paper guide](paper/README.md) for manuscript details.

</details>

## Frozen Mission2 follow-up

A committed protocol fixed channels, splits, settings, and the primary comparison
before evaluation. **148 capture arms and 36 temporal assessments completed**, but
the metadata-selected channels contain only rare nominal annotations. There are
**zero eligible anomaly events**, so fault-retention recall is unavailable—not
zero, perfect, or evidence of generalization.

At the 1,024-byte cap, paired background retains **45,935 usable consecutive inputs**
versus zero for singleton background, at nearly identical encoded cost. That measures
input availability, not fault recovery. The original group and the uninformative
primary result remain in the record.

[Mission2 results and qualification](docs/results/mission2-study.md) ·
[Committed study protocol](protocols/mission2-study-v1.md) ·
[Reproduction workflow](docs/benchmark.md)

The later OPS-SAT study checked label coverage before scoring. Validated link
requirements and engineering assessment of diagnostic usefulness remain open.

## Exploratory Mission2 Group 27 replay

The [variable-channel pilot](docs/results/group27.md) supports synchronized
groups of two through six channels. On Group 27 the original trigger never
fired. A subsequent training-calibrated trigger with paired background capture
preserved all seven forecasting positives across three annotated events.
The full archive had a higher positive rate outside those events, so this
result establishes evidence preservation only. The pilot was label-informed
and is separate from the frozen study.

## Eight-group Mission2 detector comparison

The [expanded replay](docs/results/mission2-detectors.md) covers six distinct
events across eight groups. Both calibrated policies preserved all five events
flagged by AR(1) in the full archive. A flatline rule developed after inspecting
the missed event flagged the sixth. The combined detectors also produced 26,682
unannotated episodes across the eight groups under calibrated paired capture.
This retrospective result leaves alarm workload and independent validation open.

[Method and byte contract](docs/retention-research.md) ·
[Implementation roadmap](docs/roadmap.md) · [Research plan](paper/research-plan.md) · [Development](docs/development.md) ·
[Claim/evidence ledger](paper/claims.md)
