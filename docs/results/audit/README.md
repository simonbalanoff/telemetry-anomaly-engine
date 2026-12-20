# Independent calculation and sensitivity checks

[Abstract](../../../paper/abstract-phm.pdf) · [Consolidated report](../../../paper/consolidated.pdf) · [Reference checks](../../../paper/reference-checks.md) · [Practice defense](../../../paper/defense.md)

## What was checked

We extracted the research ZIP into a temporary directory, created a new Python 3.12 virtual environment and installed NumPy 2.5.4 and pandas 2.2.3. We linked only the original OPS-SAT and Telemanom input directories. The development and validation commands regenerated both compressed result archives byte for byte. The post-study replay also passed the original checksum manifest including the GOES results. These checks concern the experiments underlying the abstract. The historical ESA studies were outside this rerun.

A second [batch implementation](../../../python/followup/independent.py) uses no imports from the original study. It independently selects eligible channels, fits a scalar ridge regression by centered covariance, computes the persistent score by sorting four errors, sorts full candidate lists in each 300-row block and checks evidence using direct row indices. It uses the published split, labels, quotas, tie-breaking and seed rules. An initial discrepancy on S-1 traced to shuffling the unsorted reservoir in the verification code. Sorting it chronologically as the packet format does resolved the discrepancy. The locked recorder and original results remain unchanged.

The batch run checks all four full-stream hit sets and the two primary policies' per-channel, per-seed retained hit sets, off-label positive counts and off-label episode counts. It runs a primary-cap selection model without wire encoding. The clean replay independently exercises the actual codec. The two checks share the same inputs and machine. No unaffiliated reviewer has certified the results.

## Abstract checklist

| Claim | Check |
| --- | --- |
| Eight policies and 64 channels | Recounted all policy names per eligible channel, checked uniqueness of label rows and training variation. The original 64-channel average would be undefined for nine channels. The reported averages use the 55 informative channels. |
| Seven-sample windows | Three neighbors on each side, no crossing packet boundaries. Overlapping windows charge unique timestamps once. The [method note](../../../paper/recorder.pdf) proves the input and displacement bounds. |
| 1,024 bytes per 300 observations | 34-byte header plus 49 records of 20 bytes gives 1,014 bytes on a full packet. The remaining 10 bytes cannot hold a record. Partial final blocks can cost less. |
| 83.0% versus 78.6% | Means of 0.830303 and 0.786364, computed per channel after averaging over eligible receivers and three seeds. The paired 95% interval from 20,000 resamples runs from −1.97 to +11.06 percentage points. |
| 46 of 55 ties | Eight wins and one loss. Reconstructed in-label endpoint sets differ on 28 tied channels for at least one receiver and seed. |
| Roughly one in eight off-label forecast flags retained | 2,618 of 21,350, or 12.26%, identical across the original three seeds. |
| 156 to 403 episodes | Recounted per channel from off-label forecast flags, separating consecutive flags more than 25 original indices apart. Nine lost parents and 256 additional fragments explain the difference. |

## Effect size, influence and completion

[Mission estimates](cohorts.csv) report mean paired differences of +1.67 points on SMAP and +9.17 on Mars Science Laboratory. The pooled estimate was +4.39 points and the median was zero. The exact two-sided sign test considers nine nonties and yields 0.0390625. It measures direction. The confidence interval measures uncertainty in the mean. The prespecified decision required both. Correlated channels could weaken the channel-resampling assumption.

[Leave-one-channel-out estimates](leave_one_out.csv) range from +2.62 points when omitting A-8 or T-8 to +6.33 points when omitting E-8. Only omitting E-8 produced a strictly positive interval. Omitting any winning channel gives a sign-test probability of 0.0703125. No channels were discarded in the primary analysis.

[Completion sensitivity](completion.csv) varies random fill across seeds 0 through 29, including the three original seeds. Hybrid scores stayed at 83.03%. Snapshot scores ranged from 74.39% to 79.85% and averaged 78.06%. All 30 differences were positive. These share events and cannot serve as 30 independent replications. Seed −1 denotes no completion, where the scores were 83.03% and 72.58% on 67,433 and 10,319 records respectively. This diagnostic has unequal expenditure.

## Receiver-side mitigation

[Grouping results](grouping.csv) simulate an online receiver that starts a new notification when the gap since the preceding positive exceeds the configured limit. It can attach later positives to the same notification. We used all received positives before consulting labels. This differs from the abstract's analysis of off-label positives alone. The first-only score counts intervals containing at least one initial notification. The history score counts intervals touched by any attached flag. Counts sum across channels and average across the three original seeds.

| Gap in positions | Forecast notifications | Started outside labels | Intervals visible from first flag | With history |
| ---: | ---: | ---: | ---: | ---: |
| 25 | 641 | 398 | 48 | 48 |
| 30 | 571 | 365 | 48 | 48 |
| 35 | 514 | 333 | 47 | 48 |
| 75 | 285 | 193 | 46 | 48 |
| 150 | 148 | 98 | 41 | 48 |

A gap of 30 cut forecast notifications by 10.9% relative to 25 while preserving the same first-flag interval counts for each of the four receivers. This setting was identified after examining the results. At 150 positions, one forecast notification even spanned multiple labeled intervals. Keep the full history available and test grouping prospectively before adopting a threshold. Original row positions are known to the simulator. Deployment would need sequence information or validated timing, and a review of actual operator responses.

## Reproduce

Install the raw files following the [transfer instructions](../transfer/README.md). From the repository root in the [documented environment](../../../REPRODUCE.md), run the following commands. The second and third commands also work offline with the bundled summaries.

```sh
export PYTHONPATH=python
python -m followup.independent
python -m followup.sensitivity
python -m unittest discover -s python/tests -p test_independent.py
```

[scores.csv.gz](scores.csv.gz) contains the per-seed, per-arm estimates. The endpoint difference flags are recorded on the hybrid row only for seeds 0–2. [episodes.csv.gz](episodes.csv.gz) contains the per-channel grouping counts. The sensitivity checks are descriptive and were added after seeing the original results.
