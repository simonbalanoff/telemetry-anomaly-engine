# Mission2 Group 27 exploratory replay

Group 27 was chosen after inspecting annotation coverage and native timestamps.
It contains channels 96–98 and three eligible anomalies. The two six-channel
candidates in the separate follow-up share one different event. This replay
does not amend either six-channel protocol.

## Results at 1,024 bytes per active hour

| Policy | Encoded bytes | Usable pairs | Events with AR(1) evidence | AR(1) positives outside annotations |
| --- | ---: | ---: | ---: | ---: |
| Full archive | — | 3,675,508 | 3/3 | 39,552 |
| Uniform | 15,587,016 | 0 | 0/3 | 0 |
| Threshold only | 520,608 | 0 | 0/3 | 0 |
| Adaptive | 3,827,904 | 0 | 0/3 | 0 |
| Paired background | 3,460,464 | 61,247 | 0/3 | 630 |
| Paired with calibrated trigger | 5,657,112 | 147,375 | 3/3 | 8,876 |

The largest evaluation difference score was 3.6854, below the fixed trigger
of 6. The training-derived trigger of approximately 0.00010984 fired 7,747
times. With paired background capture it preserved all seven positive transitions
inside the three events. The initial three packet streams had identical SHA-256
hashes in both runs. A calibrated singleton control would help isolate the
contribution of pairing.

**The AR(1) scores do not distinguish these faults well.** In the full archive,
7 of 1,110 eligible event observations (0.63%) were positive, compared with
39,552 of 3,674,380 unannotated observations (1.08%). These descriptive fractions
include all observations in each denominator. Adjacent observations are correlated.
The count of positive samples does not measure independent false alarms.
Rank-two PCA produced no event hits even on the full archive, so it cannot
establish retention performance here.

## Reproduction

Install `python/requirements-core.txt` and use a trusted ESA Mission2 archive
under `data/ESA-Mission2`. Loading the source pickles can execute code.
Run from the repository root with a fresh output directory.

```bash
python python/run_group_pilot.py --group 27 --output data/results/group27-replay
```

The runner accepts complete numeric target groups of two through six channels.
It requires identical native timestamps and lossless binary32 measurements.
It reuses the original Mission2 split and excludes training annotations from
calibration. Each packet is decoded and its retained timestamps and measurements
are checked against the source. The [report](group27.json) includes archive
and packet hashes, fitted model parameters, event IDs and sample counts.

Six-channel packets retain the original TAER v1 encoding. Other widths use
TAER v2 with a little-endian uint16 channel count after the original header.
At three channels the header costs 34 bytes, each raw record costs 24 bytes,
and an active hour holds at most 41 records under the 1,024-byte cap.
Empty threshold packets still cost 34 bytes. Actual expenditure varies by policy.

The historical benchmark and receiver bank still use six-channel bundles.
To reproduce the locked v1 study, use the original source in a separate worktree
at commit `d5366f30b9e6e61c2374e6a94734ef05a47fab10` with its matching environment.
The lock checks implementation hashes, so the extended code cannot run that lock.

## Interpretation

The original comparison used uniform, threshold-only and adaptive capture.
After seeing the fixed trigger fail, we added two exploratory arms using the
existing adjacent-pair background recorder. One keeps the original trigger.
The other triggers strictly above the 99.9th percentile of eligible consecutive
training differences in standardized units. Neither arm uses evaluation labels
during capture.

The forecasting receiver needs both original endpoints within 150 seconds.
An event counts once when any eligible observation during it exceeds the
receiver threshold and its required inputs survived. This measures retained
evidence. A hit alone cannot establish that the fault caused the score.
