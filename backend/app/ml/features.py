from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

RAW_FEATURES = [
    "air_temp_c",
    "process_temp_c",
    "rpm",
    "torque_nm",
    "vibration_mms",
    "tool_wear_min",
    "pressure_bar",
]

ENGINEERED_FEATURES = [
    "temp_delta_c",
    "mechanical_power_kw",
    "strain_index",
    "vibration_torque_ratio",
    "pressure_temp_ratio",
    "wear_squared",
]

MODEL_FEATURES = RAW_FEATURES + ENGINEERED_FEATURES

FEATURE_META: dict[str, dict[str, str]] = {
    "air_temp_c": {"label": "Air Temp", "unit": "°C", "kind": "raw"},
    "process_temp_c": {"label": "Process Temp", "unit": "°C", "kind": "raw"},
    "rpm": {"label": "Rotational Speed", "unit": "RPM", "kind": "raw"},
    "torque_nm": {"label": "Torque", "unit": "Nm", "kind": "raw"},
    "vibration_mms": {"label": "Vibration", "unit": "mm/s", "kind": "raw"},
    "tool_wear_min": {"label": "Tool Wear", "unit": "min", "kind": "raw"},
    "pressure_bar": {"label": "Pressure", "unit": "bar", "kind": "raw"},
    "temp_delta_c": {"label": "Temp Delta", "unit": "°C", "kind": "engineered"},
    "mechanical_power_kw": {"label": "Mechanical Power", "unit": "kW", "kind": "engineered"},
    "strain_index": {"label": "Strain Index", "unit": "idx", "kind": "engineered"},
    "vibration_torque_ratio": {"label": "Vib/Torque Ratio", "unit": "ratio", "kind": "engineered"},
    "pressure_temp_ratio": {"label": "Pressure/Temp Ratio", "unit": "ratio", "kind": "engineered"},
    "wear_squared": {"label": "Wear Squared", "unit": "norm²", "kind": "engineered"},
}

FAILURE_MODES = [
    "Healthy",
    "Thermal Dissipation",
    "Overstrain",
    "Power Failure",
    "Tool Wear",
    "Bearing/Vibration",
]

RECOMMENDED_ACTIONS: dict[str, str] = {
    "Healthy": "Equipment operating inside nominal envelope. Continue scheduled condition monitoring.",
    "Thermal Dissipation": "Inspect cooling fans, heat exchanger fins, and coolant flow; verify ambient intake clearance and clean clogged filters.",
    "Overstrain": "Reduce cutting/press feed load immediately, inspect tooling for chipping, and schedule drivetrain torque calibration.",
    "Power Failure": "Audit motor current draw, VFD inverter phase balance, and supply voltage stability; verify load coupling alignment.",
    "Tool Wear": "Replace worn cutting tool/insert or screw sleeve at next cycle stop and recalibrate zero-point offset.",
    "Bearing/Vibration": "Schedule ultrasonic bearing inspection, check shaft laser alignment, inspect mounting bolts, and replenish lubrication.",
}

SENSOR_RANGES: dict[str, dict[str, float]] = {
    "air_temp_c": {"min": 18.0, "max": 42.0, "step": 0.1},
    "process_temp_c": {"min": 28.0, "max": 52.0, "step": 0.1},
    "rpm": {"min": 950.0, "max": 2800.0, "step": 10.0},
    "torque_nm": {"min": 12.0, "max": 95.0, "step": 0.5},
    "vibration_mms": {"min": 0.5, "max": 14.0, "step": 0.1},
    "tool_wear_min": {"min": 0.0, "max": 280.0, "step": 1.0},
    "pressure_bar": {"min": 2.0, "max": 14.0, "step": 0.1},
}

DEFAULT_FLEET_BASELINE: dict[str, dict[str, float]] = {
    "air_temp_c": {"mean": 26.8, "std": 1.9},
    "process_temp_c": {"mean": 37.2, "std": 1.6},
    "rpm": {"mean": 1530.0, "std": 155.0},
    "torque_nm": {"mean": 39.5, "std": 7.5},
    "vibration_mms": {"mean": 2.6, "std": 0.75},
    "tool_wear_min": {"mean": 92.0, "std": 52.0},
    "pressure_bar": {"mean": 6.4, "std": 0.85},
    "temp_delta_c": {"mean": 10.4, "std": 0.9},
    "mechanical_power_kw": {"mean": 6.2, "std": 1.0},
    "strain_index": {"mean": 3.6, "std": 2.1},
    "vibration_torque_ratio": {"mean": 0.068, "std": 0.022},
    "pressure_temp_ratio": {"mean": 0.172, "std": 0.024},
    "wear_squared": {"mean": 0.28, "std": 0.26},
}


def engineer_features_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df[RAW_FEATURES].copy().astype(float)
    out["temp_delta_c"] = out["process_temp_c"] - out["air_temp_c"]
    out["mechanical_power_kw"] = out["torque_nm"] * out["rpm"] * (2.0 * math.pi) / 60000.0
    out["strain_index"] = (out["torque_nm"] * out["tool_wear_min"]) / 1000.0
    out["vibration_torque_ratio"] = out["vibration_mms"] / (out["torque_nm"] + 1.0)
    out["pressure_temp_ratio"] = out["pressure_bar"] / (out["process_temp_c"] + 1.0)
    out["wear_squared"] = (out["tool_wear_min"] / 200.0) ** 2
    return out[MODEL_FEATURES]


def engineer_features_dict(reading: dict[str, Any]) -> dict[str, float]:
    air = float(reading["air_temp_c"])
    proc = float(reading["process_temp_c"])
    rpm = float(reading["rpm"])
    torque = float(reading["torque_nm"])
    vib = float(reading["vibration_mms"])
    wear = float(reading["tool_wear_min"])
    pressure = float(reading["pressure_bar"])
    return {
        "air_temp_c": air,
        "process_temp_c": proc,
        "rpm": rpm,
        "torque_nm": torque,
        "vibration_mms": vib,
        "tool_wear_min": wear,
        "pressure_bar": pressure,
        "temp_delta_c": proc - air,
        "mechanical_power_kw": torque * rpm * (2.0 * math.pi) / 60000.0,
        "strain_index": (torque * wear) / 1000.0,
        "vibration_torque_ratio": vib / (torque + 1.0),
        "pressure_temp_ratio": pressure / (proc + 1.0),
        "wear_squared": (wear / 200.0) ** 2,
    }


def compute_baseline_stats(df: pd.DataFrame) -> dict[str, dict[str, float]]:
    feat_df = engineer_features_df(df)
    stats: dict[str, dict[str, float]] = {}
    for col in MODEL_FEATURES:
        std = float(np.std(feat_df[col].values))
        stats[col] = {
            "mean": round(float(np.mean(feat_df[col].values)), 4),
            "std": round(max(std, 1e-4), 4),
        }
    return stats
