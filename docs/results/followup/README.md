# Where interval retention hides differences

[Consolidated paper](../../../paper/consolidated.pdf) · [Submission materials](../../../paper/submission.md) · [Frozen transfer study](../transfer/README.md) · [Claim audit](../../../paper/audit.md)

These analyses followed the transfer results. None changes the original decision. The advantage over ranked snapshots remains uncertain. The comparisons below use the same three reservoir completion seeds at the primary cap unless specified.

![Ties by retained evidence and sensitivity of episode counts to the permitted gap](diagnostics.png)

## Why 46 channels tied

The two policies kept the same interval IDs for each detector and seed on all 46 tied channels. On 37 they preserved every recoverable interval. On two they preserved some intervals. On seven they missed all recoverable intervals. Those seven channels had just 17 in-label positive endpoints in total, two or three per channel, each requiring five consecutive inputs. Five channels had only persistent forecast error evidence and two had only mean shift evidence. Nine channels with no full-stream hits were never counted as ties.

The interval metric hides a difference on **28 of the 46 ties**. For at least one receiver and seed, one method preserved a positive endpoint that the other lost. This explains why equal interval scores need not indicate equivalent selection. The observations cannot determine independently whether the detectors were sensitive enough to identify genuine faults.

## Alarm workload

Every retained off-label positive was present in the full stream. Removing positive endpoints can open gaps within an episode. Count each original episode with no surviving positive as lost. Count each surviving fragment after the first per original episode as extra. With a gap of 25 indices, the identity is exact for every channel, receiver, arm and seed.

| Hybrid receiver | Original episodes | Lost | Extra pieces | Remaining episodes |
| --- | ---: | ---: | ---: | ---: |
| Forecast | 156 | 9 | 256 | 403 |
| Level | 94 | 11 | 219 | 302 |
| Mean shift | 177 | 73 | 55 | 159 |
| Persistent | 179 | 123 | 172 | 228 |

The forecast recorder kept 2,618 of 21,350 off-label positives. Extending the gap from 25 to 75 indices lowered the hybrid count from 403 to 202, but can merge distinct events. Choosing a gap needs an operational criterion. An unlabeled interval might contain a real event. No independent adjudication or operator workload logs were available, so neither specificity nor labor hours can be estimated reliably.

## Robustness

We froze training, varied one input property at a time and recomputed each receiver on the altered stream. Seeds determine reservoir fill only. For each stochastic perturbation we used one reproducible draw per channel, seeded from the first eight hex digits of the channel name's SHA-256. The same draw is shared across policies. This measures scenario sensitivity, with no estimate of variability over other draws.

| Scenario | Forecast | Level | Mean shift | Persistent | Retained off-label forecast positives |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 48/48 | 33/35 | 45/49 | 38/46 | 2,618 |
| Gaussian noise, 5% of training standard deviation | 47/48 | 34/35 | 45/48 | 39/45 | 4,413 |
| 10% independent removal | 48/48 | 33/35 | 46/49 | 38/45 | 2,818 |
| Every second row | 45/45 | 29/30 | 43/49 | 37/42 | 3,438 |
| Uniform integer steps of 6–18 synthetic seconds | 48/48 | 33/35 | 43/49 | 38/46 | 2,334 |

The denominator includes only intervals that had full-stream evidence in both conditions. A hit may occur at a different endpoint. Missing samples are removed before scoring, so windows use successive surviving arrivals under the original gap rule. Slowing the cadence increases the fraction of samples that fit. Within each scenario both arms paid identical packet costs. Costs can vary between scenarios. Noise raised full-stream off-label forecast positives from 21,350 to 38,041. Conditioning on recoverability alone obscures this effect.

## An additional timestamped instrument series

We archived NOAA SWPC's [GOES X-ray flux](https://services.swpc.noaa.gov/json/goes/primary/xrays-7-day.json) and [flare list](https://services.swpc.noaa.gov/json/goes/primary/xray-flares-7-day.json) on 20 December 2026. These links roll forward. The compressed JSON files in this directory retain the actual response bodies. See [NOAA's measurement and event definitions](https://www.swpc.noaa.gov/products/goes-x-ray-flux).

GOES-18 provided 10,076 one-minute long-band flux values with UTC timestamps. We used an exploratory split at 07:00 UTC on 15 December, with 2,892 training and 7,184 test samples. Training excluded 14 labeled flares. Three pairs of flare intervals share a boundary, so all intervals include their start and exclude their end. In the test period, only seven of 15 flares had forecast evidence, six had persistent evidence and four had shift evidence. None had level evidence. At 256 bytes per hour the hybrid kept seven, five and four respectively, versus six, five and four for snapshots. The recorders transmitted 30,480 bytes each per seed. The full table covers all three budgets.

The flare list depends on the flux product. This is an independent instrument series with published timing and a different event type. **An additional native-time spacecraft-fault replication remains open.** The [ESA collection](https://zenodo.org/records/15237121) contributed development data from its first two missions. Mission3 has categorical targets. Numeric interpolation error on arbitrary codes is unsuitable. [OPS-SAT](https://zenodo.org/records/15108715) also informed development. [Telemanom](https://github.com/khundman/telemanom) anonymizes time. A new fault study needs timestamped numeric housekeeping measurements and reviewed incident intervals on a held-out spacecraft.

## CPU and memory

The [optimized recorder](../../../python/followup/fast.py) checks only timestamps in each incoming window against the existing set. It preserves the locked source and is used throughout the follow-up. Closing work drops from quadratic in the number of slots to expected O(K log K) under ordinary hashing. The new implementation matched every primary hybrid packet stream on the 64 external channels across three seeds, including reason flags.

![CPU time by slot budget](timing.png)

On an Apple M2 Max, closing 4,096 slots dropped from 48.931 to 7.415 ms. Total CPU time fell from 120.887 to 84.752 ms. At 49 slots closing took 0.090 versus 0.092 ms, a negligible difference. Both versions peaked at 98,266 traced bytes at 49 slots and 8,374,729 at 4,096. The synthetic benchmark feeds K disjoint qualifying windows in 7K samples, alternates execution order, warms up once and reports nine-run medians. Timing uses process CPU and includes the serialization guard. A separate pass measures traced Python allocations, including the extra packet encoding used for verification. The benchmark excludes analysis and reservoir completion. It cannot predict flight processor performance.

## Files and replay

Each result CSV has a compressed counterpart with per-channel and per-seed rows except ties and performance. Summary CSVs sum within seed, then average seeds. Never add counts across seeds or different receivers. The stress and GOES tables include full and retained interval counts, denominators restricted to common intervals, labeled positive endpoint counts, shared endpoints and off-label positive counts. Alarm tables include original and retained counts, lost parents and extra fragments. Gap units are seconds for GOES and synthetic seconds for Telemanom.

Use the [release instructions](../../../REPRODUCE.md). The post-study replay checks all primary transfer digests for both policies, verifies decoded samples and recomputes the original hit sets before writing summaries.
