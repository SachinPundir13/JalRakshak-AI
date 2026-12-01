# Synthetic SCADA v5 generator notes

V5 is an explicitly synthetic, reduced-order **steady-state hydraulic surrogate**. It is not a transient hydraulic solver, EPANET, a calibrated distribution network, or utility SCADA. It exists for controlled software/ML research and to expose which assumed signals a model can learn.

## Model structure

- Seven tree edges connect a supply head to four terminal demand zones. The sensor set retains seven node pressure channels and five partially observed edge-flow channels from v4.
- For each five-minute sample, terminal demand is summed over downstream leaves. Leak discharge is added to the affected edge and all measured upstream edges. Hazen-Williams head loss is applied along each edge to estimate downstream pressure.
- Demand/leak/head interactions are iterated up to 20 times as a fixed-point approximation. This does not reproduce transient propagation or solve a general looped network.
- Leak discharge follows `q = 0.62 * area * sqrt(2 * g * pressure_head)`. Leak diameters use synthetic v4 bands: small 1.2–3.0 mm, medium 3.2–8.0 mm, large 8.2–18.0 mm. These are not field severity standards.

## Randomized inputs and faults

Every scenario gets randomized pipe length (120–900 m), inside diameter (0.12–0.36 m), Hazen-Williams roughness (105–145), source head (38–60 m), terminal demand, diurnal phase, and independent random seed. Demand includes morning/evening peaks, a shared AR(1) component, terminal-specific AR(1) variation, and sparse short pulses. Pump head includes smooth daily variation and an optional 30–180 minute disturbance independent of leak status.

Leak scenarios contain one or two distinct edge locations. Onset is randomized between hours 16 and 24 under the default 48-hour, five-minute configuration. Sudden leaks reach full opening at onset. Gradual leaks ramp over 3–12 hours. Sensor measurements add pressure noise (assumed standard deviation 0.03–0.12 m), pressure offsets and slow drift, flow gain error (0.985–1.015), flow noise (assumed 0.5–2% of channel scale), sparse spikes, and at most two per-scenario dropout/stuck/drift failure placements. These assumed instrument ranges are not claimed to match a specific utility or sensor model.

## Windows, labels, and splits

- Each model sample is a 2-hour window of 24 five-minute values with a 1-hour stride.
- The label is positive when the window end is later than the scenario's event step. Therefore a window that straddles onset is labelled positive; this differs from v4's `window_start >= fixed_event_step` rule.
- Every six-hour baseline reference contains only samples strictly before that window. The first six hours of each scenario are excluded as operational warm-up, so baseline availability cannot encode scenario time. Subsequent missingness represents sensor faults; no future observations are used to backfill it.
- The default experiment stratifies complete scenarios into 360 train, 120 validation, and 120 test scenarios before model fitting. No scenario appears in more than one split. Overlapping windows stay inside their source scenario split.
- Validation clean-window scores determine the operating threshold (empirical 95th percentile). Validation AP selects a model. The test set is not used to select models, features, or thresholds.

## Known design limits

1. The topology is a tree with only five of seven edge flows observed. Consequently the legacy `FLOW_RESIDUAL_*` derived channels are partial proxies, not complete mass-balance residuals; they must not be interpreted as exact conservation violations.
2. Customer demand is prescribed and not pressure-dependent. Leak effects are quasi-steady; no water hammer, wave travel, loops, valve/pump controls, tanks, pipe condition, or operational response exists.
3. Sensor noise and demand distributions are assumptions. There is no calibration to BattLeDIM, KIOS, a utility, or a documented instrument specification.
4. The event labels are generated from injected events. They do not validate that the model can identify real leaks.
5. A 6-hour median/MAD baseline is a useful causal feature experiment, not a validated operational anomaly detector. Baseline contamination after a long event is possible.
6. Event starts are randomized only within a limited 16–24 hour range; the model has not been evaluated under arbitrary time-of-day/event distributions or network transfer.

The canonical assumptions and all run parameters are serialized in each run's `generation_config.json`.
