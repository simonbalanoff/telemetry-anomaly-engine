# Mission2 detector comparison

All eight groups passed the source checks. The seven additional groups
contain three distinct faults. AR(1) flagged two of them, `id_631` and
`id_644`, in the full archive and after both calibrated capture policies.
The first hit on `id_644` came 4 hours, 14 minutes and 6 seconds after onset.
No detector in the initial comparison flagged `id_635` in any of its four
groups, even on the full archive.

## Results across all eight groups

| Input | Encoded MiB | PCA hits | AR(1) hits | Persistent hits | AR(1) unannotated episodes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full archive | — | 1/6 | 5/6 | 2/6 | 31,329 |
| Uniform | 118.39 | 0/6 | 0/6 | 0/6 | 0 |
| Threshold only | 5.12 | 1/6 | 1/6 | 1/6 | 804 |
| Adaptive | 31.73 | 1/6 | 1/6 | 1/6 | 2,842 |
| Paired | 30.32 | 1/6 | 1/6 | 1/6 | 3,746 |
| Calibrated paired | 38.94 | 1/6 | 5/6 | 1/6 | 26,680 |
| Calibrated singleton | 40.34 | 1/6 | 5/6 | 1/6 | 26,161 |

Calibration accounts for the observed gain in AR(1) event coverage.
Pairing retained 875,199 scorable unannotated transitions versus 398,981
for singleton capture, with no additional event ID flagged. Uniform retained
no consecutive pairs. Its zero AR(1) episodes reflect zero opportunities.

The persistence filter reduced unannotated episodes to 2,695 on calibrated
paired capture but retained evidence only for `id_631`. Even in the full
archive, the filter missed all three Group 27 events. Keep the original
AR(1) scores available when isolated changes matter.

## Follow-up after inspecting the missed event

Both Group 11 channels stayed constant throughout the roughly 25-hour
`id_635` annotation. That observation motivated a separate [flatline
experiment](mission2-flatlines.json). Each group triggers when identical
observed vectors span longer than the longest clean training run in that
group. A change or a gap over one hour resets the run. Excluded training
observations break runs. With sparse capture, identical retained values
cannot prove that every intervening measurement was constant.

| Input | Earliest Group 11 flatline hit after onset | Flatline episodes outside annotations | Combined AR(1) and flatline episodes outside annotations |
| --- | ---: | ---: | ---: |
| Full archive | 25 min 48 s | 6 | 31,335 |
| Calibrated paired | 44 min 40 s | 2 | 26,682 |
| Calibrated singleton | 32 min 40 s | 5 | 26,166 |

The rule flagged `id_635` in groups 11, 12, 14 and 31. This adds one
distinct ID, bringing the union of both detectors to six of six under all
three inputs. The result is retrospective. The high number of AR(1)
episodes and the small, previously inspected event set preclude a claim
of reliable fault detection on new data.

## How to reproduce

Use trusted ESA Mission2 pickle archives in `data/ESA-Mission2`, the Python
dependencies in `python/requirements-core.txt`, and a fresh output path.
From the repository root run the following commands.

```bash
python python/run_detector_study.py --output data/results/detector-replay
python python/evaluate_detectors.py --root data/results/detector-replay
python python/evaluate_flatlines.py --root data/results/detector-replay
```

All three commands accept `--workers` and `--source`. The first writes the training
artifacts, packets and per-group reports. The second checks the source and
packet hashes, verifies the retained measurements against the originals
and cross-checks the PCA and AR(1) counts against the first run. It writes
[detectors.json](mission2-detectors.json), including per-group event counts,
first-hit delays in microseconds, training thresholds and scoring exposure.

The third command reuses the packet streams to write the flatline comparison.

## What counts as a hit

The [exploratory protocol](../../protocols/group-detectors.md) fixes the groups
and comparisons. This study uses the original Mission2 chronological split.
Training omits annotated observations. No score crosses the evaluation split.
The PCA reconstruction score uses rank one for two channels, two for three
channels and three for six channels. The AR(1) score is the largest absolute
standardized prediction error across channels. The persistence detector uses
the second largest of four consecutive AR(1) scores. A single spike cannot
trigger it. Each detector must exceed its own 99.9th training percentile.

A hit requires a positive score ending inside an eligible annotation. AR(1)
requires both original observations. Persistence requires all five, with no
gap above 150 seconds. The recorded delay starts at annotation onset and ends
at the first qualifying sample. It excludes packet delivery time.

An event ID counts once if any eligible group has evidence. The seven groups
outside the initial pilot cover only three distinct IDs. The previous pilot
alone contributes three more. Positive samples outside annotations are grouped
into episodes separately within each group, starting a new episode after
more than five minutes between positives. Episodes in multiple groups may
coincide. These are proxies for review workload, not verified false alarms.
Sparse capture can reduce this count by removing scoring opportunities.

All policies have a separate 1,024-byte cap per active hour per group.
The budget includes packet headers. Encoded totals vary with the number
of observations actually retained. The calibrated arms use each group's
training 99.9th percentile of standardized first differences. Their only
policy difference is whether background slots retain single samples or pairs.

The group selection used known annotations. This run also exposes groups 14
and 31 before the proposed six-channel v2 study. Any later work using those
groups should disclose that exposure. The original v1 result remains unchanged.
