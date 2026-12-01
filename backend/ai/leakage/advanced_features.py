"""Causal, sensor-level features for 5-minute water-network SCADA series.

All features are indexed to a day and use readings available through that day
only. Sensor topology is optional: correlations are created only when an
authoritative neighbor map is supplied by the dataset owner.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

NIGHT_START = "01:00"
NIGHT_END = "05:00"
HISTORY_DAYS = 28


def _robust_mad(values: np.ndarray) -> float:
    values = values[np.isfinite(values)]
    if not len(values):
        return float("nan")
    median = np.median(values)
    return float(np.median(np.abs(values - median)))


def _cusum_pair(values: pd.Series, allowance: float = 0.5) -> tuple[pd.Series, pd.Series]:
    """One-sided standardized CUSUMs; missing warm-up values remain missing."""
    positive = np.full(len(values), np.nan, dtype="float64")
    negative = np.full(len(values), np.nan, dtype="float64")
    c_pos = c_neg = 0.0
    for idx, value in enumerate(values.to_numpy(dtype="float64")):
        if not np.isfinite(value):
            continue
        c_pos = max(0.0, c_pos + value - allowance)
        c_neg = min(0.0, c_neg + value + allowance)
        positive[idx], negative[idx] = c_pos, c_neg
    return (pd.Series(positive, index=values.index), pd.Series(negative, index=values.index))


def _sensor_features(
    readings: pd.Series,
    *,
    channel: str,
    sensor: str,
) -> tuple[pd.DataFrame, pd.Series]:
    # Night operation is the existing BattLeDIM observation window. A day is
    # scored at its end; aggregating that day's 01:00-05:00 window is causal.
    night = readings.between_time(NIGHT_START, NIGHT_END).resample("D")
    level = night.median()
    spread = night.std()
    prefix = f"sensor__{channel}__{sensor}__"
    prior = level.shift(1)
    prior_median = prior.rolling(HISTORY_DAYS, min_periods=14).median()
    prior_mad = prior.rolling(HISTORY_DAYS, min_periods=14).apply(_robust_mad, raw=True)
    robust_scale = 1.4826 * prior_mad
    robust_scale = robust_scale.where(robust_scale > np.finfo(float).eps)
    robust_z = (level - prior_median) / robust_scale

    cusum_up, cusum_down = _cusum_pair(robust_z)
    short_mean = level.rolling(3, min_periods=2).mean()
    previous_mean = level.shift(3).rolling(14, min_periods=7).mean()
    features = pd.DataFrame(
        {
            prefix + "night_median": level,
            prefix + "night_std": spread,
            prefix + "rolling_mean_3d": short_mean,
            prefix + "rolling_std_7d": level.rolling(7, min_periods=4).std(),
            prefix + "rolling_median_7d": level.rolling(7, min_periods=4).median(),
            prefix + "historical_deviation_28d": level - prior_median,
            prefix + "historical_robust_z_28d": robust_z,
            prefix + "cusum_positive": cusum_up,
            prefix + "cusum_negative": cusum_down,
            prefix + "change_3d_vs_previous_14d": short_mean - previous_mean,
        },
        index=level.index,
    )
    return features, level


def advanced_daily_features(
    frames: Mapping[str, pd.DataFrame],
    *,
    sensor_neighbors: Mapping[str, Sequence[str]] | None = None,
) -> pd.DataFrame:
    """Build pressure/flow sensor features without future-looking operations.

    ``sensor_neighbors`` maps sensor names to verified directly adjacent sensor
    names. With no topology evidence, no spatial/correlation feature is made.
    """
    parts: list[pd.DataFrame] = []
    levels: dict[str, dict[str, pd.Series]] = {"pressure": {}, "flow": {}}
    for frame_name, channel in (("Pressures", "pressure"), ("Flows", "flow")):
        frame = frames.get(frame_name)
        if frame is None:
            continue
        if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
            raise ValueError(f"{frame_name} must use a unique, increasing DatetimeIndex")
        # Import at call time to keep the original experiment module usable and
        # avoid a module-import cycle. The baseline uses only prior same-week data.
        from ai.leakage.battledim_experiment import weekly_baseline

        residuals = frame.astype("float64") - weekly_baseline(frame)
        for sensor in frame.columns:
            sensor_features, level = _sensor_features(
                residuals[sensor], channel=channel, sensor=str(sensor)
            )
            parts.append(sensor_features)
            levels[channel][str(sensor)] = level

    if not parts:
        return pd.DataFrame()

    output = pd.concat(parts, axis=1)
    # Compact network-level distribution summaries keep the model tractable
    # given BattLeDIM's small 2018 event count while retaining individual
    # sensor features for ablation experiments.
    for channel in ("pressure", "flow"):
        prefix = f"sensor__{channel}__"
        for metric in (
            "historical_robust_z_28d",
            "historical_deviation_28d",
            "cusum_positive",
            "cusum_negative",
            "change_3d_vs_previous_14d",
        ):
            columns = [c for c in output if c.startswith(prefix) and c.endswith("__" + metric)]
            if not columns:
                continue
            values = output[columns]
            agg_prefix = f"aggregate__{channel}__{metric}__"
            output[agg_prefix + "median"] = values.median(axis=1)
            output[agg_prefix + "p90"] = values.quantile(0.9, axis=1)
            output[agg_prefix + "max_abs"] = values.abs().max(axis=1)

    # Local correlation only when supplied with real adjacency metadata. It is
    # calculated over a trailing window and therefore never uses future rows.
    for channel, sensors in levels.items():
        for sensor, neighbors in (sensor_neighbors or {}).items():
            if sensor not in sensors:
                continue
            for neighbor in neighbors:
                if neighbor not in sensors or neighbor == sensor:
                    continue
                corr = sensors[sensor].rolling(HISTORY_DAYS, min_periods=14).corr(sensors[neighbor])
                output[f"correlation__{channel}__{sensor}__{neighbor}__28d"] = corr
    return output
