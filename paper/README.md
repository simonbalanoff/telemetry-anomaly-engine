# Research reports

**[Consolidated research paper](consolidated.pdf)** · [PHM abstract](abstract-phm.pdf) ·
[Evidence audit](audit.md) · [Reproduction guide](../REPRODUCE.md)

The [follow-up analysis](../docs/results/followup/README.md) explains the
46 channel ties, decomposes alarm fragmentation and reports robustness,
native-time GOES instrument results and performance measurements.
The primary transfer comparison remains inconclusive.

[Independent calculations and sensitivity checks](../docs/results/audit/README.md) · [Practice defense](defense.md) · [Reference checks](reference-checks.md)

[Transfer study](transfer.pdf) · [Source](transfer.tex) · [Protocol](../protocols/transfer.md) · [Results and build instructions](../docs/results/transfer/README.md)

The seven-page follow-up covers the protected-window recorder, OPS-SAT ablations and the SMAP and MSL transfer test. Build it with `make -C paper transfer` from the root. The earlier report below retains its original snapshot.

**Preserving Fault Evidence under Telemetry Budgets: Causal Retention and Receiver Requirements**

**Simon Balanoff · Technical Report, Version 1.2 · December 19, 2026**

[Read the current PDF](draft.pdf) · [LaTeX source](main.tex) ·
[Research plan](research-plan.md) · [Claim/evidence ledger](claims.md)

Version 1.2 adds the [independent OPS-SAT study](../docs/results/opssat.md).
The frozen primary comparison favored adaptive paired capture by 44.8 percentage
points. A secondary local linear error control retained the most segments.
The PDF is an unreviewed technical report. The filename preserves existing links.

## Scope and central findings

Event counts, context, temporal input availability, and delivered evidence are
different outcomes. Mission1 shows substantial context loss without an event-count
change and a pointwise/temporal mismatch under a disabled trigger. An adjacent-pair
control partially addresses the temporal failure on that same development archive.

The frozen Mission2 subset contains no anomaly labels: its 148 capture arms and
36 temporal assessments yield an **uninformative primary fault-retention comparison**.
The measured 45,935 paired inputs concern availability, not anomaly recovery. The
report preserves this attempt, the fixed selection rule, and the source-category
verification. It does not replace the group after viewing results.

The main text emphasizes definitions, methods, the development and independent studies, and their
limits. Complete Mission1 cap/control grids and synthetic checks appear in appendices.
Related work now includes operational burst prioritization, anomaly-guided science
downlink, the published ESA benchmark, OPS-SAT, compression, and streaming controls.
These comparisons do not establish algorithmic novelty. The report also discloses
AI-assisted implementation/drafting and its unreviewed technical-report status.

## Build and refresh

From the repository root, with Tectonic and a thumbnail renderer installed:

```bash
make -C paper preview
python python/snapshot_paper.py --check
```

The build writes `paper/build/main.pdf`, then refreshes `paper/draft.pdf`,
`paper/preview.jpg`, and `paper/snapshot.json`. Commit the three snapshot files
with manuscript changes. The snapshot manifest binds the PDF and preview to the
LaTeX, bibliography, generated tables, and figures. It does not require identical
PDF bytes across compilers. The report date is fixed for this version; update it
and the version deliberately for a future release.

GitHub opens the tracked PDF from the repository. The root README links it through
a first-page image. CI verifies snapshot hashes, regenerates the synthetic table,
and builds the manuscript with latexmk; it does not publish or commit a release.
A conventional pdflatex/BibTeX toolchain also supports the standard article source.

## Reproduce the evidence

The [benchmark guide](../docs/benchmark.md) documents experiment inputs, commands,
receiver calibration, delivery assumptions, and independent-mission protocol locks.
Small reports are tracked; trusted official mission archives and large packet
streams are obtained or generated separately.

Generated tables must come from completed reports, not manual numeric edits:

- `python/run_retention_demo.py`: synthetic validation table.
- Native, randomized, and ablation runners: their respective `--latex` outputs.
- `python/summarize_retention_benchmark.py`: mismatch/delivery tables and figure.
- `python/summarize_retention_sequence.py`: temporal and adjacent-pair comparison.

For future revisions, preserve source-fixed denominators, exact native observations,
actual byte expenditure, and the distinction between exploratory and independent
results. The [implementation roadmap](../docs/roadmap.md) separates implemented
software from external evidence still needed. Venue-specific formatting, affiliation,
and any required disclosures should be resolved before preparing a submission.

## Version record

Version 1.0, preserved in Git before the Mission2 run, reported Mission1 development
only. Version 1.1 adds the frozen follow-up and explicitly records its empty anomaly
denominator. The source/preparation protocol commit is `3c1ed90`; the pre-evaluation
lock commit is `d5366f3`. This local record is not third-party preregistration.
The [Mission2 result](../docs/results/mission2-study.md) links all completed reports.
`python/report_mission2_study.py` regenerates its qualification table and the
cross-phase input-requirement figure from completed reports and the verified source.


Version 1.2 includes the equal-cost development benchmark and the completed
OPS-SAT comparison. Commit `fdb630234208` froze the protocol and training
fits before June scoring. Run `python python/report_opssat.py docs/results/opssat-v1`
with the original segments CSV available to regenerate the new table and figure.

## Exploratory companion

[The priority recorder with protected windows](recorder.pdf) specifies the
follow-up design. See the [prior work assessment](../docs/recorder-novelty.md)
for the scope of the claims. The companion is separate from the version 1.2
snapshot. Rebuild and check its selection rules from the repository root.

```sh
make -C paper recorder
PYTHONPATH=python python3 -m unittest discover -s python/tests -p test_recorder_formal.py
```
