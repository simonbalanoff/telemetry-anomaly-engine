# Unsent review request

Suggested reviewer from the [Colorado State statistics directory](https://statistics.colostate.edu/person/?id=C04B5B7DBEEDF8FA5B469BE716B9DD9C) is Professor Piotr Kokoszka, whose interests include time series. For a signal processing critique, [Professor Mahmood Azimi-Sadjadi](https://www.engr.colostate.edu/ece/people/mahmood-azimi-sadjadi/) is another possible reviewer. This draft has not been sent.

**To** Piotr.Kokoszka@colostate.edu

**Subject** Feedback on a CSU student’s spacecraft telemetry abstract

Dear Professor Kokoszka,

I’m Simon Balanoff, a Colorado State student working on an independent project about preserving diagnostic evidence when spacecraft telemetry is limited. I’m preparing an abstract for the 2027 PHM Society conference. Would you be willing to give me a brief critique of the abstract below?

I’d particularly value your perspective on whether the comparison is clear and whether the conclusions are appropriately cautious given the number of tied channels. Even a few comments would help.

Thank you for your time,  
Simon Balanoff

**Preserving Diagnostic Evidence Under Bandwidth Constraints: A Context-Aware Approach to Spacecraft Telemetry Retention**

A spacecraft recorder can preserve the peak of an anomaly while discarding the measurements a ground team needs to diagnose it. Gaps in the transmitted record can also make a single sustained alarm appear to be several separate episodes. We study how to allocate a fixed telemetry budget when the ground team’s diagnostic tests differ from the onboard capture trigger. Our recorder reserves space for routine observations, ranks seven-sample windows around abrupt changes, and fills the remaining space with individual measurements that deviate most from a straight line between their neighbors. Overlapping windows share storage. We derive a lower bound on the number of complete input sequences available to a downstream detector and quantify how many previously selected measurements can be displaced by protecting a window. After developing the method on satellite telemetry, we fixed the evaluation protocol and compared eight recording policies on 64 channels from the Soil Moisture Active Passive satellite and the Mars Science Laboratory rover. We evaluated detectors for unusual levels, forecast errors, shifts in the local mean, and persistent forecast errors. For each detector, we considered only annotated intervals it flagged in the full record. An interval counted as preserved if the recorder retained every original input to at least one flag within it. At 1,024 bytes per 300 observations, the proposed recorder preserved 83.0 percent of recoverable intervals compared with 78.6 percent for ranked snapshots, averaging across eligible detectors within each channel and then across channels. The paired 95 percent bootstrap confidence interval for the difference included zero, leaving the advantage uncertain. The policies tied on 46 of 55 informative channels. In more than half of these ties, they preserved different positive decisions within the same intervals. We then grouped forecast flags outside annotated intervals into episodes, starting a new episode whenever successive flags were more than 25 sample positions apart. The recorder retained only about one in eight of these flags, yet gaps split surviving sequences and raised the episode count from 156 to 403. Counting retained events alone can therefore hide changes in diagnostic evidence and apparent alarm workload. We recommend evaluating which decisions remain reproducible and how often transmission gaps fragment alarms.
