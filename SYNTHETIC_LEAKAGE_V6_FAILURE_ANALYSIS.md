# V5 small-leak failure analysis for v6 planning

This is a descriptive audit of the **already reported v5-003 held-out synthetic test**, using the frozen v5 HistGradientBoosting artifact at its original validation-calibrated threshold. It does not fit a model or choose a threshold. The v5 test is not fresh/unseen for the v6 paired experiment; reuse is intentional per the request and limits the strength of any final claim.

## Observed errors

- Small leak events: **5/16 detected**, **11/16 missed** (31.3% event recall).
- Sudden: 3/8 detected. Gradual: 2/8 detected. These counts are too small for reliable mode conclusions.
- The saved v5 manifest includes edge/location labels, onset mode/time, sensor-failure count, pump-disturbance flag, severity band, and split. Location counts are very sparse (mostly 1–4 events per location or location combination), so apparent location differences are descriptive only.
- For detected versus missed events, the median across available sensor values of pressure delta versus prior baseline was +0.118 m versus −0.023 m. Median flow delta was about `9.57e-5` versus `1.11e-4 m³/s`. The missed group did **not** have uniformly smaller aggregate flow changes, and detected small leaks did not show a uniform pressure drop. This indicates sensor/location/operating-condition effects and cross-sensor inconsistency; it does not support a single amplitude threshold.

## What cannot be diagnosed from the frozen v5 artifacts

The saved generation manifest does not retain each event's exact hole diameter, individual pipe length/diameter/roughness, terminal demand traces, clean pre-noise hydraulic signals, per-sensor noise/drift realizations, or which sensor failed. Therefore the failure analysis cannot determine whether misses were caused by the lower end of the small-hole band, a long/thick pipe, a noisy sensor at the relevant branch, or demand masking. These quantities must be persisted in a future generator run before causal failure attribution is possible.

The v5 network observes only five of seven edge flows, and derived residuals are incomplete. Its demand process is prescribed rather than pressure-dependent. The measured time series contain only assumed noise/fault distributions. The simulator has no transient propagation. These limitations likely constrain the discriminative signal, but the v5 test alone cannot quantify each contribution.

## Implications for v6 experiments

The preregistered v6 direction is to test causal 6-hour and 12-hour references, directional pressure/flow CUSUM, within-window change features, and cross-sensor response consistency on the same v5 scenarios. The 12-hour comparison excludes windows before 12 hours to avoid encoding missing-history availability as event time. No 24-hour reference is used because event onset can occur before a complete 24-hour baseline and post-event history would contaminate it.

The test set will be used once for the requested paired v5/v6 report after validation selects features/models/thresholds. This remains a paired synthetic comparison, not an independent real-world evaluation.

Machine-readable event summaries are saved beside v5-003 as `small_leak_failure_analysis.json`; the analysis command log is `backend/test-results/v5-small-leak-failure-analysis.log` (exit code 0).
