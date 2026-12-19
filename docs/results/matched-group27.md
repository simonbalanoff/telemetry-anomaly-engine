# Equal-cost development replay

Mission2 Group 27 contains three previously examined events. All eight
[policies](../../protocols/matched-design.md) transmitted identical byte
counts in every one of 15,312 active hours. A shared reservoir completed
unused slots. Seed 0 is a development check.

| Hourly cap | Actual bytes per policy | Uniform | Reservoir | Threshold | Periodic pairs | Swinging door | Linear error | Singleton | Paired |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 256 | 3,828,000 | 0 | 0 | 0 | 0 | 3 | 3 | 3 | 3 |
| 512 | 7,502,880 | 0 | 0 | 0 | 0 | 3 | 3 | 3 | 3 |
| 1,024 | 15,587,616 | 0 | 0 | 1 | 0 | 3 | 3 | 3 | 3 |
| 2,048 | 31,022,112 | 0 | 0 | 2 | 1 | 3 | 3 | 3 | 3 |

Cells count events with retained AR(1) evidence out of three recoverable
events. Full-archive PCA found none, so its retention fraction is undefined.
The paired recorder ties both interpolation-based controls at every cap.
This experiment establishes no advantage over those controls.

At 1,024 bytes, paired capture preserved 213,427 scorable transitions outside
annotations and produced 6,402 unannotated episodes. Swinging door preserved
115,723 and produced 907. Episode counts can rise when thinning splits a
cluster of positives. Fewer scoring opportunities can also suppress episodes.
These counts do not measure confirmed false alarms.

[Per-policy CSV](matched-group27.csv) · [Full results and packet hashes](matched-group27.json)

## Reproduce

Use trusted Mission2 data with the Python core dependencies. Choose a fresh
output directory. Additional seeds can be passed through `--seeds 0 1 2`.

```bash
python python/run_matched.py --output data/results/matched-replay
python python/summarize_matched.py data/results/matched-replay/matched.json --output data/results/matched-replay/table.csv
```
