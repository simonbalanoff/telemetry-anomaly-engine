# What the priority recorder contributes

Targeted literature review, 19 December 2026 · [Method note](../paper/recorder.pdf) · [Exploratory results](results/replacement/README.md)

The [subsequent transfer study](results/transfer/README.md) tests the proposed comparisons below. The assessment records the evidence available before that experiment.

## Assessment

The strongest contribution is a measured tradeoff between isolated evidence and consecutive evidence under the same serialized byte cap. The design makes this tradeoff explicit by protecting a bounded union of overlapping neighborhoods before admitting individual points. The [method note](../paper/recorder.tex) connects this choice to the number of complete receiver inputs and the cost in displaced samples.

I found no exact match for the entire selection rule in the works below. The evidence for broad algorithmic novelty is weak. Priority replacement, event neighborhoods, periodic coverage and local interpolation error all have close precedents. An exact combination of parameters alone would be a weak research contribution. A stronger paper would show which components matter against the closest alternatives on previously unseen telemetry.

**Suggested paper claim**

> We examine how a causal recorder can allocate a fixed packet budget between individual observations and complete temporal neighborhoods. We bound the number of receiver inputs that protection makes available and the displacement it can cause. On a reused OPS-SAT archive, ranked neighborhoods preserved substantially more evidence for two five-sample receivers at a small cost in one-step forecasting evidence.

## Closest precedents

| Source and relevant mechanism | Overlap and remaining distinction |
| --- | --- |
| [Souček et al., Solar Orbiter Time Domain Sampler, 2021, p. 6](https://www.aanda.org/articles/aa/pdf/2021/12/aa40948-21.pdf#page=6) ranks waveform snapshots, replaces lower quality entries and includes regular snapshots. | Closest flight precedent. Ranked fixed neighborhoods and routine coverage already coexist. Here overlapping contexts share timestamp slots, while residual capacity buys ranked individual samples. |
| [Sahasranand et al., Anomaly-Aware Adaptive Sampling for Electrical Signal Compression, 2022](https://ece.iisc.ac.in/~htyagi/papers/krs-fj-gg-aj-ht22.pdf) retain high fidelity blocks around detected anomalies and decimate ordinary periods. | Pre-event and post-event preservation is established. Our recorder compares competing events at epoch close under a hard raw-record limit. The signal domain and representation differ. |
| [Dejaegere and Sakr, bandwidth-constrained trajectory simplification, 2024, §§3–4](https://ceur-ws.org/Vol-3651/BMDA-11.pdf) evaluate windowed priority simplifiers including BWC-SQUISH. [Muckell et al., SQUISH](https://www.cs.albany.edu/~jhh/publications/muckell.com.geo10.squish.pdf) propagate discarded priority to neighbors. | Direct precedent for time budgets and removing low priority candidates. Our point scores always use the original neighbors. Deletion never updates another priority. The protected unit can span several points. |
| [Steinarsson, Downsampling Time Series for Visual Representation, 2013, Algorithm 4.1](https://ggalmazor.com/assets/SS_MSthesis.pdf#page=42) ranks original-neighbor triangles within buckets. | For regular scalar samples, our residual induces the same ordering on a shared candidate set. On irregular data it divides twice the area by the outer time span and scale. We rank across the epoch and separately reserve coverage. |
| [Ahmed et al., PASS, 2022](https://doi.org/10.1145/3511918) study sampling that preserves trends and anomalous features. | Preserving anomaly structure during reduction is established. Our test requires the actual timestamped inputs of a positive full-stream receiver endpoint. Visual preservation alone cannot establish that condition. |

## Adjacent work and the evaluation question

- [Baker et al., MMS burst management](https://doi.org/10.1007/s11214-014-0128-5) prioritize burst intervals for return. [Finley et al., 2024](https://doi.org/10.1029/2024EA003753) use statistical structure in space science measurements for prioritization. These motivate event ranking. Operational workflows, science utility and housekeeping segment recall are different objectives.
- [NASA's Remote Agent work, p. 20](https://ntrs.nasa.gov/api/citations/19990052840/downloads/19990052840.pdf#page=20) describes priority management of limited telemetry storage. [EP4723575A1](https://patents.google.com/patent/EP4723575A1/en) also describes prioritizing subsets of anomaly-related data. These are technical precedents for selective retention. This review makes no legal assessment.
- [Miśkowicz, Send-on-Delta, 2006](https://www.mdpi.com/1424-8220/6/1/49) uses displacement from the last reported value. Our trigger compares adjacent arrivals, so the existing difference control does not replicate send-on-delta. [Swinging-door trend compression](https://doi.org/10.1016/0098-1354(94)E0042-L) is represented by a capped vertex control in this project.
- [CCSDS 124.0-B-1](https://ccsds.org/publications/bluebooks/entry/3213/) and the [ESA POCKET+ demonstration](https://opssat.esa.int/activities/pocket) address lossless housekeeping compression. Such coding could change the number of observations that fit. Our bound assumes fixed record sizes. Comparing a variable-rate codec requires charging actual coded bytes and restart metadata.
- [Hollmig et al., 2017](https://doi.org/10.1016/j.is.2016.11.001) study compression and change-detection combinations. [Muñiz-Cuza et al., CAMEO, 2026, Fig. 16](https://openproceedings.org/2026/conf/edbt/paper-21.pdf) examine downstream anomaly detection under simplification. Evaluating detection after reduction also has precedent. Our narrower endpoint asks whether an already positive decision can still be made with all its original inputs, without reconstruction.
- The comparison uses [Vitter's reservoir sampling](https://doi.org/10.1145/3147.3165) for shared completion. That experimental device removes a spending difference and can itself contribute hits. It is separate from the selection rule.

## How much the current evidence supports

At 1,024 bytes per active channel-hour, each policy used 108,498 bytes across 107 channel-hours. The [archived rows](results/replacement/arms.csv) report retained anomalous segments conditional on full-stream detection. Each column has its own denominator. A segment may contribute to several columns.

| Policy | AR(1) / 212 | Level / 44 | Mean shift / 90 | Persistent error / 88 |
| --- | ---: | ---: | ---: | ---: |
| Point ranking only | 211 | 42 | 3 | 3 |
| Coverage and points, context disabled | 211 | 42 | 3 | 3 |
| Coverage and earliest qualifying windows, then points | 205 | 42 | 37 | 47 |
| Coverage and ranked windows, then points | 208 | 42 | 71 | 79 |

With the same coverage and point ranking, adding ranked protection changes counts by −3, 0, +68 and +76. Ranking instead of taking early windows changes them by +3, 0, +34 and +32. These are net counts. Matching totals need not imply identical selected samples or identical segments. At 256 bytes, removing coverage improved forecast retention from 95 to 110 segments, so the coverage rule also has a cost.

Capture uses no receiver output at runtime. Receiver requirements informed the design after inspecting these seven channels on two days. Ten completion seeds test sensitivity to filling unused capacity. They provide no independent mission replication. Correlated segments, shared detector inputs and conditional denominators preclude interpreting the table as physical fault recall, a universal ranking or an operational false-alarm result.

## Highest priority comparisons still missing

1. **Ranked snapshots with background coverage.** Use the same trigger, seven-sample candidates, ranking and strata. Spend all remaining capacity on complete snapshots, then use shared completion. Compare separate snapshot charges with timestamp deduplication. This Solar Orbiter-inspired control isolates the value of residual point ranking and overlap accounting. It would be a simplified analogue of the flight system.
2. **Updated-neighbor simplification.** Adapt a bandwidth-constrained SQUISH variant to scalar time-value pairs with the same epoch capacity. Specify endpoint treatment, timestamp interpolation and priority redistribution. Compare with fixed-neighbor point ranking before adding any protected windows. This checks whether a stronger point baseline closes the gap.
3. **Triggered blocks with routine decimation.** Keep fixed neighborhoods chronologically and sample ordinary intervals periodically with the remaining quota. The existing earliest-window control still ranks individual points. Replacing that step isolates its contribution relative to ordinary decimation.
4. **Separate the ranking terms.** Compare change alone, residual alone and their sum on the same qualifying windows. Vary width and quota on development data only. Include a true last-reported-value control if making event-sampling claims.

Freeze the chosen adaptations, training rules, caps, fill order and a primary receiver comparison before opening an untouched archive. Record realized bytes, pre-completion occupancy, input availability, retained positive segments and nominal episodes. Report paired gains and losses by independent event cluster where the data support it. A result that disappears against ranked snapshots would narrow the claim to the value of preserving neighborhoods.

## Review scope

This was a targeted search of public scholarly and technical sources, including arXiv, publisher and proceedings pages, NASA, ESA and CCSDS material. Search concepts included spacecraft telemetry prioritization, burst buffers, event-triggered sampling, anomaly-aware compression, pre-trigger and post-trigger retention, bandwidth-constrained simplification, triangle downsampling and downstream change detection. Priority went to methods sharing a decision rule, resource constraint or evaluation endpoint. The review is selective and does not establish priority over all prior implementations or cover unpublished flight software.
