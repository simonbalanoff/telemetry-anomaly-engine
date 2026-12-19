# Exploratory replacement study

The June OPS-SAT scores and timing pattern were known before this study.
Keep the original seven channels, frozen calibration, hourly costs, ten seeds
and eight controls. No new independent claim follows from reuse of these data.

Test the following explanations and design decisions on all four caps.

1. Measure when the original adaptive paired recorder exhausts its trigger
   quota relative to each segment's first full-archive AR(1) hit.
2. Compare first arrivals with replacement by score among the same candidates.
   Use first differences and local interpolation errors separately, each
   qualified at its clean training 99.9th percentile. Also compare the two
   scores without thresholds under the same top-K rule.
3. Test a bounded recorder with per-stratum coverage, protected seven-sample
   windows around strong transitions and interpolation-ranked replacement.
   Remove coverage, protected context and context ranking separately.
4. Test AR(1), standardized level, a five-observation change in mean and
   persistent forecast errors. Reject windows across gaps over 150 seconds.
   Each detector uses clean training only, with a strict 99.9th percentile
   cutoff. Use the same endpoint and full-archive denominator rules for every
   policy within a detector. Record nominal scoring opportunities and episodes.

The primary descriptive view is 1,024 bytes per active channel-hour. Report
other budgets and seed ranges, preserve null denominators and disclose losses.
No retuning on these outcomes. Mechanism probes measure selection effects
on the observed archive. They do not establish performance on future faults.
