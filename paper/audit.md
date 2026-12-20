# Evidence audit for the consolidated report

This audit covers the research claims in the consolidated manuscript and initial abstract. The historical reports retain their original scope. No result establishes an optimal policy, a physical fault recovery rate or flight readiness.

| Claim | Evidence and check | Scope |
| --- | --- | --- |
| Earlier common caps allowed different spending | [ESA development report](sections/native-study.tex) and [native results](../docs/results/native-retention.json) | Prior published project artifacts, no new raw ESA run |
| Fixed Mission2 cohort contained no eligible anomalies | [Selection and denominator](sections/mission2-study.tex), [annotation audit](../docs/datasets/mission2-annotation-support.json) | Empty denominator gives no treatment estimate |
| OPS-SAT adaptive 108, swinging door 13 and linear 211 of 212 | [Frozen comparison](../docs/results/opssat.md) and [archived arms](../docs/results/opssat-arms.csv) | Original comparison only |
| Table 1 isolates development settings | [Development rows](../docs/results/transfer/development.csv) | Reused data, no optimal width or weight claim |
| Fixed bytes, causality, endpoint lower bound and displacement | [Derivations](recorder.pdf) and [batch equivalence](../python/tests/test_recorder_formal.py) | Valid finite scores, fixed-width records and original-neighbor windows. Displacement compares matched priority orders and completion |
| Eight policies, 64 channels, 83 intervals, 55 informative channels | [Eligibility](../docs/results/transfer/qualification.json), [source lock](../protocols/transfer.lock.json) and [archive checks](../python/tests/test_transfer.py) | Indexed released data with test-dependent scaling |
| Tables 2–3 and Figures 1–2 | [Paired contrasts](../docs/results/transfer/paired.csv), [receiver totals](../docs/results/transfer/validation.csv), [figure script](transfer_figures.py) | The pooled 1,024-byte snapshots contrast alone is primary. The 95% interval crosses zero. Directional p alone does not satisfy the rule |
| Why 46 channels tied and 28 differed internally | [Tie classifications](../docs/results/followup/ties.csv), [per-seed endpoints](../docs/results/followup/stress.csv.gz) | Exact observed interval agreement. No inference of intrinsic event difficulty |
| Forecast episode increase from 156 to 403 | [Alarm decomposition](../docs/results/followup/alarms.csv) and [tests](../python/tests/test_followup.py) | Lost nine parent episodes and added 256 fragments. Unreviewed off-label positives are a workload proxy |
| Channel influence and completion | [Recalculation and sensitivity audit](../docs/results/audit/README.md) | Post-study analysis. Additional seeds share the same events |
| Table 4 and receiver grouping | [All-flag grouping](../docs/results/audit/grouping.csv) | All flags are grouped before consulting labels. Counting initial flags can miss events inside an existing episode |
| Table 5 and sensitivity to perturbations | [Stress rows](../docs/results/followup/stress.csv) | Descriptive, one perturbation realization per channel. Different altered streams have different opportunities |
| GOES forecast evidence for seven of seven recoverable events | [Native replay](../docs/results/followup/goes.csv) and [source notes](../docs/results/followup/README.md) | Seven of 15 full-stream events were forecast-recoverable. Solar flares supply no spacecraft-fault validation |
| Figure 4 and resource measurements | [Benchmarks](../docs/results/followup/performance.csv), [optimized code](../python/followup/fast.py), [equivalence checks](../python/followup/study.py) | Synthetic process time and Python allocations. No practical speedup demonstrated at the primary cap |
| Prior work and originality | [Literature review](../docs/recorder-novelty.md) | Targeted review. The paper makes no first-in-field claim |

See also the [reference checks](reference-checks.md) and [abstract calculations](../docs/results/audit/README.md).

The transfer decision and uncertainty calculations are unchanged. Follow-up analyses were chosen after seeing results. No third party has independently verified the local freeze, review or archive.
