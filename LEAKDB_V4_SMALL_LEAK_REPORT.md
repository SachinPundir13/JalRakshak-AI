# LeakDB V4 small-leak failure analysis

## Finding

The V3 miss was **`Hanoi:701`**, a supplied-label `incipient_small` event (diameter 0.021887 m, node 5). Its positive labels span sample indices 14,252-14,498: 247 half-hour rows, or 123.5 simulated hours. The label file was not changed.

The V3 detector did not form an alarm, so event detection delay is **undefined / not detected**, not zero. The underlying frozen V2 model did produce three isolated scores at or above the V3 threshold of 0.65 during the event:

| Absolute sample index | Minutes after first positive label | Approximate elapsed time |
|---:|---:|---:|
| 14,265 | 390 | 6.5 hours |
| 14,305 | 1,590 | 26.5 hours |
| 14,309 | 1,710 | 28.5 hours |

Those threshold rows have a longest consecutive run of only one. V3 requires three consecutive positive rows and starts an alarm only on the third row; therefore no alarm was activated. The event-interval probability mean was 0.0997, maximum 0.7449, and just 3/247 rows met 0.65. The maximum score over the entire scenario was 0.9267, outside the positive-label interval, so high scores elsewhere did not establish this event.

## Comparison with successful incipient-small events in the same network

| Scenario | Diameter | Positive rows | Positive interval | Scores >=0.65 in event | Longest run >=0.65 | V3 event result |
|---|---:|---:|---:|---:|---:|---|
| Hanoi:701 | 0.02189 m | 247 | 123.5 h | 3 | 1 row | Missed |
| Hanoi:656 | 0.03532 m | 3,908 | 1,954 h | 77 | 16 rows | Detected |
| Hanoi:687 | 0.04019 m | 6,426 | 3,213 h | 3,551 | 253 rows | Detected |

The two successful comparators had longer labeled intervals and larger diameters, but these three cases are too few to establish a severity-performance law. Hanoi:656 is also instructive: its mean event score (0.0556) was below Hanoi:701's (0.0997), yet it had a 16-row high-score run. Persistence, not average score alone, determined the V3 episode outcome.

## Sensor and feature evidence

For a descriptive network-wide view, each row's median was calculated across the modality's channels, comparing the 24 hours before the label onset with the positive-label interval. These are not calibrated physical balances and do not pair corresponding sensors.

| Scenario | Pressure median change | Flow median change | Demand median change |
|---|---:|---:|---:|
| Hanoi:701 (miss) | +0.458 | -19.800 | -9.000 |
| Hanoi:656 (detected) | -1.283 | +17.100 | +7.200 |
| Hanoi:687 (detected) | -0.816 | +16.200 | +9.000 |

On Hanoi:701, pressure did not show a network-wide median drop and both flow and demand medians fell. That contrasts with the two successful examples, but cannot prove why the leak was missed: sensor noise, location, demand, and channel relationships are not independently identified by these aggregate summaries.

The existing 24-hour causal pressure-min z feature had median -0.236 during Hanoi:701's positive interval; the 24-hour flow-max z median was +1.248. Comparable successful examples had pressure-min z medians -0.246/-0.256 and flow-max z medians +1.242/+1.211. Thus these interval-level feature summaries overlap. They do not reveal a simple separable feature threshold. Their temporal ordering and persistence differ, and V3's learned scores mostly remained low. The V3 score model pools channel distributions into summaries rather than retaining a stable sensor identity, which is a plausible limitation for a localized event, not a proven causal explanation.

## Root-cause conclusion and limits

**Directly established:** the V3 episode rule missed the case because the frozen model never produced three consecutive scores >=0.65 during the labeled event. It produced only three isolated threshold crossings in 123.5 hours.

**Likely contributing factors, not proven:** the smaller diameter and much shorter positive interval provide less repeated evidence; the network-wide pressure/flow/demand pattern was not the same as the two detected examples; the pooled summary representation may dilute a localized signal. LeakDB does not provide enough field-grade sensor calibration or ground truth to attribute the miss to a specific hydraulic cause.

The V4 work therefore tested causal short persistence summaries and modest positive weighting using V1 development groups only. It did not retune on this already-opened V3 test. See `LEAKDB_V4_MODEL_COMPARISON.md`; the outcome did not justify replacing V3.
