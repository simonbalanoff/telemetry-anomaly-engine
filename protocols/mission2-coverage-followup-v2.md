# Mission2 annotation-qualified follow-up — version 2

## Status and exposure

This is a new, explicitly label-informed pilot, not a replacement for study v1
and not a label-blind confirmation. Before this document, the complete source
metadata and anomaly-category counts were inspected: groups 14 and 31 each have
one evaluation anomaly, the same event ID (`id_635`). Their native timestamp
vectors were checked and match within each group. No detector scores or capture
outcomes on these groups have been inspected. The v1 result remains uninformative.

## Qualification and inclusion

Audit every complete numeric target metadata group. Publish channel-level and
group-level distinct event IDs, using original intervals and event-level boundary
censorship. Use the original split: training before 2001-10-01T00:00:00Z;
evaluation [2001-10-01T00:00:00Z, 2003-07-01T00:00:00Z), on anonymized timelines.

For this six-channel pilot, include **every** complete group with exactly six
Target=YES, Categorical=NO channels and at least one fully contained evaluation
Anomaly event. Rare Event is not a fault. Do not combine arbitrary channels, pad
smaller groups, interpolate, fill, or intersect away observations. Require exact
synchronized native timestamps, nonempty training/evaluation, and finite lossless
binary32 measurements. Report any integrity rejection without substituting a group.
This rule includes groups 14 and 31; both must be reported, regardless of outcomes.
Eligibility here is annotation-based candidacy: actual source-eligible denominators
must additionally account for native sample support and overlapping exclusions.

One shared fault is a feasibility test only. Group/channel repetitions and random
seeds are not independent faults; no significance or cross-mission generalization
claim is permitted. No numerical coverage threshold is claimed to ensure power.

## Fixed analysis

Transfer protocols/cross-mission-v1.json unchanged. Run all 148 capture arms and
36 selected temporal assessments for each group with the existing frozen receiver
implementation. Receivers fit only eligible training data; no evaluation tuning.
Primary contrast: disabled-trigger paired versus singleton background, AR(1),
1,024-byte hourly cap. Report actual bytes, paired event IDs/outcomes, source-eligible
and full-archive recoverable counts. Zero recoverability is uninformative for this
contrast even if annotations exist. Do not select the better group, budget, seed,
or receiver. Other arms are descriptive. Preserve false-positive/exposure and delay
outputs, without treating correlated samples as independent trials.

Before execution, freeze and commit this protocol, coverage audit, preparation
implementation, bundle manifests, environment and benchmark locks. Keep the v1
code/lock untouched. Record all attempts. Publish results even if no method recovers
the shared event. Source qualification and the original negative attempt must appear
in the paper. A subsequent stronger study needs more distinct faults and a new
prospectively specified evaluation; this pilot cannot supply that replication.
