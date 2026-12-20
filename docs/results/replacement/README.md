# How replacement changes the evidence a recorder keeps

**Exploratory follow-up.** The frozen [OPS-SAT comparison](../opssat.md)
motivated this design. The same seven channels and two days of June data
were reused. The new result measures a tradeoff on an observed archive.
The subsequent [SMAP and MSL transfer study](../transfer/README.md) evaluates this recorder on processed, indexed telemetry.

At 1,024 bytes per active channel-hour, keeping seven-sample windows around
large changes cost three forecast hits compared with ranking individual
points by interpolation error. It gained 68 mean-shift hits and 76 persistent
error hits. All arms spent 108,498 bytes each.

| Downstream score | Recoverable segments | Original paired | Local linear error | Replacement with context |
| --- | ---: | ---: | ---: | ---: |
| AR(1) forecast | 212 | 108 | **211** | 208 |
| Level | 44 | 12 | **42** | **42** |
| Five-sample mean shift | 90 | 30 | 3 | **71** |
| Persistent forecast error | 88 | 38 | 3 | **79** |

![Retention by budget for four receivers](detectors.png)

Each panel divides hits by the number of anomalous segments that receiver
flagged in the full archive. The level curves for linear error and the new
recorder overlap. The counts in the table are constant across ten seeds.
A receiver hit is a positive endpoint with all required original inputs.
The same segment can contribute to multiple rows. Do not add them.

## Why interpolation won the original comparison

**The first recorder ran out of trigger slots.** Its separate detail quota
filled in 47 of 107 active channel-hours. Of the 212 recoverable forecasting
segments, 104 had their first full-archive hit after that quota filled.
The original paired recorder retained 2 of those 104 and 106 of the other
108. Interpolation retained 103 and 108, respectively. The new recorder
retained 101 and 107. In a seed-zero trace, 102 of the original recorder's
104 missed segments contained a qualifying trigger after exhaustion with
a missing positive endpoint and an in-hour predecessor. This identifies
blocked opportunities. Reallocating slots could also displace earlier hits.

**Selection score matters as well as replacement.** Among the same candidates
above the clean training 99.9th percentile of interpolation error, keeping the
first arrivals retained 188.2 forecasting segments on average. Keeping the
largest errors retained 208.2. With a first-difference threshold both rules
retained 81.4 on average. Without a threshold, keeping the largest differences
retained 79 versus 211 for the largest interpolation errors. These are
controlled comparisons at the same cost with the same reservoir completion.

A simple step illustrates the distinction. On a regularly sampled flat
signal that jumps and stays at the new level, the first difference peaks
at the first new value. Interpolation assigns half the jump magnitude to
each of the two points bracketing the step. Retaining both supplies the
transition that AR(1) needs. This example explains how the score can help.
The replay does not identify the physical causes of individual anomalies.

## What the replacement recorder does

The [implementation](../../../python/replacement_recorder.py) processes
observations chronologically. At the primary cap it can transmit 49 records.
It reserves the first observation in each of four occupied time strata and
keeps bounded candidate pools. A point's local error becomes available when
its next neighbor arrives. A trigger window becomes available after three
following samples. Windows cannot cross the hourly boundary or gaps over
150 seconds.

At hour close, the recorder accepts whole seven-sample windows in descending
order of standardized trigger magnitude plus local error. The window quota
is 60% of capacity rounded down, with space for at least one whole window
when possible. Overlapping windows share slots. Unused slots go to the
highest-error points, then to the common reservoir for exact cost matching.
The number of strata is the larger of one and the integer part of capacity
divided by ten. The guarantee covers occupied strata only. The two candidate
heaps each hold at most one packet capacity of entries. A window entry
references seven samples. This costs more working memory than the wire cap.

Removing protected context reduced mean-shift and persistent hits to three
each. Taking the earliest eligible windows instead of ranking them produced
37 and 47 hits. Removing the coverage reservation gave the same four counts
at 1,024 bytes but improved forecasting from 95 to 110 hits at 256 bytes.
At that small cap plain interpolation kept 146. Reserve coverage only if
the temporal spread itself matters to the intended use.

## Detector checks and workload

Use absolute standardized level, absolute standardized ridge AR(1) error,
the absolute difference between the mean of the first three and the mean
of the last two values in a five-observation window, and the second largest of four consecutive AR(1)
errors. Each detector strictly exceeds its own 99.9th percentile fitted on
clean pre-June windows. Missing inputs invalidate the score. Training
exclusions and gaps over 150 seconds break windows. The persistent score
shares the forecasting model, so these are related tests.

At the primary cap the new recorder retained evidence for 30/30, 11/11,
20/20 and 21/22 recoverable overlapping time clusters in table order. It
produced 8, 0, 2 and 1 nominal episodes respectively. The original paired
recorder produced 5, 0, 1 and 0. Nominal scoring opportunities differ by
policy. The records do not establish false-alarm rates or correct diagnosis.

## Supplementary stress checks

Use seed zero at 1,024 bytes. For simulated loss, independently drop each
retained observation using ten shared random masks per channel. Keep the
original denominator and require all native inputs. Loss occurs after
capture and does not refund bytes. These are sample deletions, not a radio
packet loss model.

| Missing samples | New recorder AR(1) / 212 | Mean shift / 90 | Persistent / 88 |
| --- | ---: | ---: | ---: |
| None | 208 | 71 | 79 |
| 5% | 201.0 | 60.0 | 67.4 |
| 20% | 170.8 | 32.2 | 37.9 |

For a different acquisition cadence, take alternating rows separately in
training and evaluation and refit on each new training stream. Test both
starting phases. Full-archive recoverability changes. The new recorder kept
117/118 and 112/112 forecast hits, 23/24 and 25/27 mean shifts, and 52/57
and 48/53 persistent hits. Plain interpolation kept 118/118 and 112/112
forecast hits, zero mean shifts and two persistent hits in each phase.
These tests use the same underlying signals.

## Host profile

On CADC0872, 52,110 preloaded observations, 1,024 bytes per active hour,
seed zero and CPython 3.12.2 on ARM64 macOS, the new recorder processed
about 407,000 observations per second, compared with 474,000 for original
paired capture and 495,000 for linear error. Peak additional traced Python
allocations were 57,030, 35,110 and 41,250 bytes respectively. The profile
uses one warmup and the median time of five passes. A separate pass measures
allocations. It includes reservoir completion and serialization, excludes
input construction, trigger scoring and downstream assessment, and does
not measure embedded RAM or flight performance.

## Reproduction

Use the [qualified source](../../datasets/opssat.md) and the same Python
environment as the frozen run. Use a new output directory. The archived
channel reports allow all primary tables and the figure to be regenerated
without loading the source. The stress and timing benchmarks require it.

```bash
python python/run_replacement.py --output data/results/replacement-replay
python python/report_replacement.py data/results/replacement-replay
python python/stress_replacement.py --output data/results/stress-replay.json
python python/profile_replacement.py --output data/results/profile-replay.json
```

[Selection rules](../../../protocols/replacement-exploration.md) ·
[All detector and policy outcomes](arms.csv) ·
[Quota exhaustion](timing.csv) · [Stress checks](stress.json) ·
[Host timing and allocations](profile.json) · [Vector figure](detectors.pdf)

The 16 selection rules, four budgets, ten seeds and four detectors give
2,560 aggregate rows. All eight existing capture policies reproduced the
frozen packet hashes for all seven channels, four budgets and ten seeds.
The new prototype appears as `hybrid` in the tables. `first_context`
keeps eligible windows in arrival order. `no_context` and `no_coverage`
remove one reservation each. `diff_best` and `linear_best` rank the
above-threshold candidates. `threshold` and `linear_first` keep the
first eligible arrivals. `diff_top` and `linear_error` rank without a gate.
