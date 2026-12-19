# OPS-SAT independent evaluation

**The primary comparison favored adaptive paired capture by 44.8 percentage
points.** A second finding matters for recorder design. The simpler local
linear error control kept evidence for 103 additional segments at the same
cost. It waits for the next observation, ranks the buffered middle point by
its deviation from a straight line, and can replace a lower-ranked point
until the hour closes.

![Retained fraction by cost and first full-archive hit time](opssat.png)

## What was measured

The [local freeze](../../protocols/opssat-v1.md) at commit
`fdb63023420850a1f767e49051719df24ca13a9a` preceded outcome scoring.
The single completed run used seven separately calibrated OPS-SAT channels,
258,132 June observations, four caps, eight policies and ten shared reservoir
seeds. Each policy used 108,498 application bytes at the 1,024-byte cap,
including headers for 107 active channel-hours and 5,243 original samples.
Costs matched within every hour. Capture used no segment boundaries.

The full AR(1) receiver flagged 212 of 328 anomalous segments. The primary
denominator is those 212 segments. The remaining 116 had no qualifying
receiver score before capture. A hit required both original observations
for a positive forecast error ending inside the segment. No pair could
cross a gap over 150 seconds.

| Policy at 1,024 bytes | Mean retained / 212 | Range across seeds | Mean clusters / 30 | Mean nominal episodes |
| --- | ---: | ---: | ---: | ---: |
| Local linear error | 211 | 211–211 | 30 | 12 |
| Adaptive paired | 108 | 108–108 | 25 | 5 |
| Adaptive singleton | 108 | 108–108 | 25 | 4 |
| Threshold | 81.4 | 78–83 | 22.7 | 4.3 |
| Swinging door | 13 | 13–13 | 10 | 0 |
| Periodic pairs | 4 | 4–4 | 2 | 1 |
| Reservoir | 0.3 | 0–2 | 0.3 | 0 |
| Uniform | 0 | 0–0 | 0 | 0 |

The prespecified policies both retained 13 segments. Adaptive paired alone
retained 95, swinging door alone retained none and neither retained 104.
Relative to all 328 annotated segments, adaptive paired retained 32.9%.
The adaptive singleton retained exactly the same segment IDs, so the gain
over swinging door cannot be attributed to pairing alone.

Nominal episodes group nominal positive endpoints within five minutes per
channel. At the primary cap, paired capture supplied 542.4 scorable nominal
pairs on average, swinging door 1,579.9 and local linear error 1,008. Median
first-hit delays among each policy's own hits were 120.5, 135 and 121 seconds,
respectively. The different hit sets prevent a direct speed comparison.
No operational false-alarm or delivery guarantee follows from these counts.

## Uncertainty and limits

All ten paired differences were +44.8 points. Overlapping anomaly intervals
formed 36 time clusters, 30 recoverable. The primary contrast became +50.0
points after grouping. Omitting each cluster in turn gave segment differences
from +43.6 to +50.0 points. This deletion check was exploratory. None of these
ranges is a population confidence interval. Seeds vary the sampling of two
days of curated fragments, and annotations may describe related events.

The right panel is also exploratory. Segments are grouped by the minute of
their first positive full-archive endpoint. Paired capture retained 46/48 in
the first quarter of an hour and 10/52 in the last. Local linear error retained
48/48 and 51/52. Early quota use is a possible explanation. The experiment
did not isolate it from changes in cadence or segment mix.

## Verification and files

- [Primary contrasts](opssat-primary.csv), [per-channel counts](opssat-channels.csv) and [all arms](opssat-arms.csv)
- [Diagnostics](opssat-diagnostics.json), [vector figure](opssat.svg) and [paper](../../paper/draft.pdf)
- [Compressed attempt, summary and per-channel JSON files](opssat-v1/)
- [Source qualification](../datasets/opssat.md) and [locked calibration](../../protocols/opssat-v1.lock.json)

To verify and regenerate the analysis without repeating the experiment, use
the original OPS-SAT segments file and the archived results. The figure used
Matplotlib 3.11.2. The reporting script checks channel hashes, calibration,
encoded costs, denominators and per-seed differences before writing outputs.

```bash
python python/report_opssat.py docs/results/opssat-v1
make -C paper preview
```
