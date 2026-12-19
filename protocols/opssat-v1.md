# OPS-SAT v1 independent evaluation protocol

## Scope and prior exposure

Can an adaptive telemetry recorder preserve evidence of spacecraft faults under
severe bandwidth constraints, even when the downstream fault detector differs
from the onboard capture trigger?

This local freeze precedes scoring June. It records the experiment design and
implementation in Git. It is not a public preregistration. The researchers
already inspected the [source inventory](../docs/datasets/opssat.md), label
counts, split coverage, timestamp support, numeric precision and training
calibration. Mission1 and Mission2 informed the [recorder and control
selection](matched-design.md). The test concerns retention of evidence in
curated anomalous segments. It cannot identify the number of physical failures
or establish operational alert rates.

## Population

Use the checked OPS-SAT release 15108715 and the numeric anomaly field.
Sort by channel and timestamp. Use all pre-June observations for training
after excluding anomalous segments. Start fresh on June 1, 2022 at 00:00 UTC.
This split replaces the overlapping published time ranges. Use all 258,132
June observations in the seven channels named in the lock, including the one
with no anomalous segments. Account for all 328 anomalous and 769 nominal
segments. Keep channels separate, including their budgets and calibrations.

## Estimand and decision rule

The primary comparison is paired adaptive capture minus capped swinging door
at 1,024 encoded bytes per active UTC hour per channel. Use ridge AR(1)
with an intercept, ridge 0.001 and a strict clean training 99.9th percentile
threshold on absolute standardized forecast error. Require adjacent original
observations with a gap at most 150 seconds. Never bridge a missing observation
or carry a score from training into evaluation.

A segment is recoverable when at least one positive full-archive score ends
inside it. Count it as retained when both observations for at least one such
score survive decoding. Count a segment once per arm, even if many samples
qualify. The preceding input may lie outside the segment. Capture cannot use
manual segment boundaries. Calculate the fraction over all recoverable segment
IDs pooled across channels. A zero denominator gives an undefined fraction
and no primary conclusion. Report the unrecoverable IDs separately.

For each seed subtract the swinging-door fraction from the paired fraction.
The primary estimate is the arithmetic mean of the ten differences. Report
each difference, including losses and ties. A positive value favors paired
capture on this archive, a negative value favors swinging door, and zero
indicates a tie in average retained fraction. No minimum effect, statistical
significance or population-level superiority claim is prespecified. Seeds
describe sampling variation and do not increase the number of events.

## Secondary checks

Run all eight [matched policies](matched-design.md) at 256, 512, 1,024 and
2,048 bytes with seeds 0 through 9. Use the same 150-second reset rule for
capture differences and a strict clean training 99.9th percentile trigger.
Compare the exact number of encoded bytes within every active hour. Reject
any mismatch, altered timestamp or changed value. Never substitute a different
policy, budget, receiver or seed for the primary contrast.

Repeat the primary calculation on the 36 connected components of overlapping
closed anomaly intervals across channels. Group membership is transitive.
Any recoverable member makes the group recoverable, and any retained member
makes it retained. Also report per-channel segment outcomes, retained pairs,
nominal scoring opportunities, nominal positives and nominal episodes. An
episode starts at the first nominal positive endpoint or after more than
five minutes since the previous nominal positive on that channel. The first
hit delay measures microseconds from segment start to the first positive
endpoint, excluding packet delivery time. Missing hits have no delay.

## Execution and reporting

Use the local branch `study/opssat-v1` and [lock](opssat-v1.lock.json).
The lock binds the release, protocol, implementation, environment versions
and seven training fits. From the repository root, the preflight command
repeats qualification and checks calibration without calculating June scores.

```bash
.venv-convert/bin/python python/run_opssat.py verify
```

The separate outcome command requires a fresh output directory.

```bash
.venv-convert/bin/python python/run_opssat.py evaluate --output data/results/opssat-v1
```

Preserve the attempt record, every channel report and the final report.
Publish all comparisons and failures. If execution fails, retain partial
outputs, document the cause and any outcome exposure, and rerun the full
matrix in a fresh directory. Changes to frozen inputs or methods require a
new version. Do not tune against June or replace the primary contrast after
observing results.
