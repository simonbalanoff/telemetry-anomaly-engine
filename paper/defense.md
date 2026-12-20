# Practice defense

Close the paper. Answer one question out loud in 45 seconds. Open the answer, check the numbers and explain the reasoning again without looking. A strong answer states the decision, cites the evidence and names one limit.

## 1. A reviewer says the sign test gave p = 0.039. Why didn't you claim superiority?

<details><summary>Check your explanation</summary>

The sign test asks how often we won among channels where the methods differed. We won eight of nine. It treats a tiny win and a huge win equally. The mean also accounts for the size of each difference. E-8 lost a full 100 percentage points because its one recoverable interval survived only under snapshots. The average advantage was 4.39 points, but the 95% confidence interval ranged from −1.97 to +11.06. We decided in advance to require both a positive interval and consistent direction. Only the direction test passed.

Under equally likely independent signs there are 512 possible patterns for nine channels. Nine patterns have eight wins and one has nine. Counting both tails gives 20/512 = 0.0390625. The 46 ties still contribute zero to the mean. Correlated channels weaken the independence assumption.

**Follow-up.** What if we removed E-8? The interval becomes positive, but there is no independent reason to remove that channel. Dropping an inconvenient observation after seeing the result would change the question.

</details>

## 2. Walk through the algorithm without using the code.

<details><summary>Check your explanation</summary>

Subtract the 34-byte header from 1,024 bytes. At 20 bytes per observation we can fit 49 and have 10 bytes left. Reserve the first arrival in each of four time strata. A point gets a score when its next neighbor arrives. A large change gets a window score after three later arrivals reveal its full neighborhood. Keep the best 49 of each kind until close. First accept whole high-priority windows under a 29-timestamp quota, then add the highest-error points that are still absent. Sort by time. The comparison fills unused space from a shared reservoir.

**Worked example.** Windows covering indices 10–16 and 14–20 share three observations. Their union costs eleven slots. One gap-free run of eleven gives seven possible five-sample endpoints. Eleven widely separated measurements can give zero. If one observation was already reserved for coverage, it still counts toward the window quota but is sent only once.

</details>

## 3. Why seven samples and 60%?

<details><summary>Check your explanation</summary>

Seven samples give three opportunities to run a five-input detector. On OPS-SAT the shift detector kept 7, 40, 71 and 57 of 90 intervals at widths 3, 5, 7 and 11 respectively. Raising the quota from 30% to 90% moved shift hits from 42 to 83 while forecast hits fell from 211 to 180. The fixed 60% setting was a compromise. It was never proved optimal. Development used data already examined, so external results carry more weight.

</details>

## 4. How is this different from earlier work?

<details><summary>Check your explanation</summary>

Flight systems already prioritize snapshots. Time-series simplification already ranks local error. The study asks how to allocate a common packet between overlapping event neighborhoods and isolated observations when future receiver requirements differ. It derives an input-availability bound and measures exact downstream evidence at matched serialized cost. On evenly spaced scalar data the point ordering shares the same geometry as neighboring triangle area. Avoid claiming that ranking or trigger windows were invented here.

</details>

## 5. Why is equal spending important? Did random fill favor one method?

<details><summary>Check your explanation</summary>

An identical cap can hide different transmitted sizes. Before filling, the hybrid chose 67,433 records and snapshots chose 10,319. Each then sent 67,439 records. Across 30 fills, the hybrid mean stayed at 83.03% and snapshots ranged from 74.39% to 79.85%. Fill helps snapshots here. The result compares the completed policies. It does not isolate every design component. Repeated seeds reuse the same events.

</details>

## 6. Why can fewer flags produce more alarms?

<details><summary>Check your explanation</summary>

Take positives at indices 0, 20 and 40. With a 25-position gap threshold, they form one episode. Remove the middle flag and the two survivors form two episodes. In the real off-label analysis we lost nine original episodes and gained 256 fragments, so 156 − 9 + 256 = 403. Off-label means outside an annotated interval. A human would need to determine which were false alarms.

The receiver simulation groups all flags before looking at labels, so its 641 notifications have a different denominator. At 30 positions it sent 571 and preserved the same 48 forecast intervals even counting only initial alerts. At 35 it missed one. Keep attached evidence accessible, and validate the setting separately.

</details>

## 7. Where could this method fail?

<details><summary>Check your explanation</summary>

Subtle changes may never trigger. Gaps and epoch boundaries can split windows. A high-ranked event can block more useful overlapping windows. Seven tied channels depended on just two or three positive five-input endpoints each and both methods missed all of them. A changed noise distribution can increase off-label flags. The test data lack native timing, multiple channels may share incidents, and complete input availability cannot guarantee detector accuracy. The published signals used test-dependent scaling.

</details>

## 8. What did you personally contribute, and what have you verified?

<details><summary>Prepare an accurate answer</summary>

Write down decisions you personally made, calculations you can independently reproduce, and contributions from other people or tools. Use dated notes and the actual project record. Practice deriving the packet budget and the sign test yourself. Distinguish results you personally checked from checks run by the software. Leave any uncertain claim out of your spoken answer until you verify it.

</details>

**Final rehearsal.** In two minutes explain the engineering problem, why a five-sample detector fails after point selection, the 83.0% and 78.6% results, what the confidence interval allows, and one design change you would test on a new mission. Then answer what 83% does and does not mean. It is an average of conditional retention fractions, not the fraction of spacecraft faults detected.
