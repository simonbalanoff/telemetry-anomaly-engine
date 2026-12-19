# Exploratory Mission2 detector comparison

Group 27 results and all group annotation counts were already visible.
Include every numeric target group with 2–6 channels and a contained anomaly
in the original Mission2 evaluation interval (5, 9, 10, 11, 12, 14, 27, 31).
Report integrity failures and exclude no group based on scores. This separate
exploration exposes groups 14 and 31 before the proposed v2 benchmark.
It does not execute the frozen benchmark or provide blinded confirmation.

Keep the Group 27 split, training exclusions, 150-second gap reset, capture
settings and five policies. Add calibrated singleton capture to isolate
pairing. Compare PCA, AR(1), and a persistent-change detector using the
second largest of four consecutive AR(1) scores to reject isolated spikes.
Require all five original observations. Use strict exceedance of each
detector's training 99.9th percentile. No evaluation tuning.

Report full-archive and decoded evidence, first positive delay, unannotated
exposure and positive samples, and unannotated alarm episodes separated by
more than 5 minutes. Count positives by endpoint. Combine shared events by ID
with any eligible group hit and retain the group breakdown. Compare distinct
events and unannotated episode burden together. Fewer scoring opportunities
under compression can suppress both. No significance or operational claims.
