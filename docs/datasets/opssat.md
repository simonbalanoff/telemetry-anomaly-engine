# Independent dataset qualification

**Selected for a segment-level transfer test.** The [OPS-SAT release](https://zenodo.org/records/15108715)
contains [curated telemetry fragments](https://www.nature.com/articles/s41597-025-05035-3).
The [audit](opssat-qualification.json) checked all 303,493 observations for
valid timestamps, finite measurements, unique channel timestamps and consistent
segment membership. Use the numeric anomaly field. The text label does not
distinguish the two classes in this release.

The publisher's training and test time ranges overlap. For a chronological
test, use observations before June 1, 2022 UTC for fitting, and June 1–2
for evaluation. This is a custom split. No segment crosses it. June labels,
timestamp coverage and value integrity were inspected during qualification.
No detector or retention outcomes were computed for June.

Seven channels have both training and evaluation observations. Keep all
seven, including CADC0884 with only nominal June segments. CADC0886 and
CADC0890 have no June data. Process each channel separately, in timestamp
order, without using manual segment boundaries for capture. Preserve the
binary64 interpretation of the CSV values. The audit fitted AR(1) on clean
pre-June observations and ran the equal-cost recording test on pre-June
data only. Training support varies from 850 to 14,219 eligible pairs, so
extreme quantile calibration on the smallest channel is uncertain.

June has 258,132 observations, 769 nominal segments and 328 anomalous
segments. All anomalous segments have at least one endpoint with a preceding
sample within 150 seconds. The anomalous intervals form 36 connected groups
under time overlap. Neither count establishes the number of independent
faults. Only two evaluation dates and curated fragments are available.
This dataset cannot establish a mission-wide daily false alarm rate.

The [ESA Mission3 archive](https://zenodo.org/records/15237121) was also
screened using its metadata. All target channels are categorical. A numerical
difference between category codes would depend on arbitrary encoding, so
Mission3 is excluded from this numeric comparison.

## Reproduce qualification

Run from the repository root with the core requirements installed. The audit
checks the publisher's MD5 and the locally recorded SHA-256 before parsing.

```bash
mkdir -p data/opssat-ad
curl -fL https://zenodo.org/api/records/15108715/files/segments.csv/content -o data/opssat-ad/segments.csv
python python/qualify_opssat.py --output data/opssat-ad/qualification.json
```
