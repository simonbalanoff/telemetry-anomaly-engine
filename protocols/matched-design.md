# Recorder and baseline selection

> Can an adaptive telemetry recorder preserve evidence of spacecraft faults under severe bandwidth constraints, even when the downstream fault detector differs from the onboard capture trigger?

The [OPS-SAT v1 protocol](opssat-v1.md) freezes this design before the independent run. This document records development decisions made
after inspecting Mission1 and Mission2, including the Group 27 cost comparison.

## Primary comparison

Use calibrated paired adaptive capture against capped swinging-door compression
with a downstream ridge AR(1) receiver at 1,024 encoded bytes per active UTC
hour per stream. Swinging door tied both adaptive variants for event coverage
and produced fewer unannotated episodes in the development replay. Pairing
provides additional consecutive samples for future temporal receivers. Its
advantage over singleton capture remains unproven.

Report all eight policies at 256, 512, 1,024 and 2,048 bytes. Use seeds 0–9
for the independent study, sharing the reservoir within each budget and seed.
Publish each seed and the mean paired difference across seeds. Seeds measure
sampling variation on the same observations. The development check used seed 0.

## Capture and actual cost

- Process samples chronologically. Training excludes annotated anomalies.
  Score each observation by the largest absolute first difference divided
  by its channel's training standard deviation. Reset differences after gaps
  above 150 seconds. Trigger strictly above the clean training 99.9th percentile
  of eligible differences. Fit once per stream without evaluation labels.
- Use eight pre-trigger and four post-trigger samples. Reserve the ceiling
  of 20% of raw slots for background. Paired capture takes the first adjacent
  pair within each background time stratum with at most 150 seconds between
  samples. Context and pairs stay within the hour. Singleton capture uses
  the same trigger and reserves individual observations.
- Let K be the floor of (cap minus header bytes) divided by raw record bytes.
  At epoch close keep each policy's primary selection, then use a shared,
  randomly permuted Algorithm R reservoir of K observations to complete
  unoccupied slots, skipping duplicates. The reservoir alone always contains
  min(K, observations seen), so each policy transmits exactly that many raw
  observations. The recorder needs up to K additional buffered observations
  for completion. No future hour, annotation, or eventual observation count
  informs a selection. Charge only transmitted application packets.
- Retain actual timestamps and values. TAER v2 uses a 34-byte header and
  24-byte raw records for Group 27. TAER v3 uses a 34-byte header and 20-byte
  records for one binary64 OPS-SAT value, avoiding binary32 rounding.
  Decode, compare against source, enforce capacity, and reject unequal
  per-hour byte counts. No padding, interpolation credit, or zero-cost fields.

## Comparators

| Name | First choice before common reservoir completion |
| --- | --- |
| reservoir | Algorithm R uniform sample without replacement |
| uniform | First observation per equal time stratum |
| periodic_pairs | Spend the whole quota on periodic adjacent pairs, apart from odd or unfillable slots |
| threshold | First qualifying triggers up to capacity, no context |
| swinging_door | Keep the first point and original vertices when any channel closes its feasible slope interval. Use 1% of each training standard deviation as tolerance, restart after 150-second gaps, keep the last point if space permits |
| linear_error | Largest standardized deviations of a point from the line through its two neighbors, assessed one observation later within the hour and gap limit |
| singleton | Calibrated adaptive capture with singleton background |
| paired | Calibrated adaptive capture with paired background |

The [swinging-door method](https://users.iems.northwestern.edu/~ajit/papers/10%29%20Process%20trending%20with%20piecewise%20linear%20smoothing.pdf)
is adapted to a hard cap and multiple channels. The cap can truncate a trend.
No reconstruction error guarantee is claimed. All policies with reservoir
completion are separate from their earlier variable-spend versions.

## Evidence and validity

For each receiver, divide the count of eligible events with retained evidence
by the count with full-archive evidence. Report both counts, the eligible
population and the missed IDs. A zero denominator is undefined. AR(1) uses
training ridge 0.001 and a strict 99.9th percentile cutoff. Both original
consecutive observations must survive. Report unannotated episodes, scorable
exposure and first-hit delay alongside retention. PCA is secondary on
multivariate development inputs. It has no residual subspace for one channel.

For OPS-SAT use the [chronological qualification](../docs/datasets/opssat.md).
The endpoint is annotated segment retention. Report channel-level results
and a sensitivity analysis grouping overlapping intervals. Distinguish
segment evidence from verified physical fault recovery. Freeze source,
code, dependencies, endpoint definitions and exclusions before scoring June.
