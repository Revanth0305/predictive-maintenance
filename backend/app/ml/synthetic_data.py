from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

from app.ml.features import RAW_FEATURES

FLEET_PROFILES: list[dict[str, Any]] = [
    {
        "code": "CNC-01",
        "name": "Haas VF-4SS CNC Mill",
        "machine_type": "CNC Mill",
        "location": "Bay A · Precision Machining",
        "manufacturer": "Haas Automation",
        "installed_year": 2022,
        "scenario": "healthy",
        "target_failure_mode": "Tool Wear",
        "nominal": {
            "air_temp_c": 25.8,
            "process_temp_c": 36.4,
            "rpm": 1560.0,
            "torque_nm": 38.2,
            "vibration_mms": 2.3,
            "tool_wear_min": 68.0,
            "pressure_bar": 6.2,
        },
    },
    {
        "code": "HYD-02",
        "name": "Schuler 400T Hydraulic Press",
        "machine_type": "Hydraulic Press",
        "location": "Bay B · Heavy Stamping",
        "manufacturer": "Schuler AG",
        "installed_year": 2019,
        "scenario": "watch_overstrain",
        "target_failure_mode": "Overstrain",
        "nominal": {
            "air_temp_c": 27.1,
            "process_temp_c": 37.6,
            "rpm": 1440.0,
            "torque_nm": 45.5,
            "vibration_mms": 2.9,
            "tool_wear_min": 105.0,
            "pressure_bar": 7.6,
        },
    },
    {
        "code": "CMP-03",
        "name": "Atlas Copco GA55 Compressor",
        "machine_type": "Air Compressor",
        "location": "Utilities Room · North",
        "manufacturer": "Atlas Copco",
        "installed_year": 2018,
        "scenario": "critical_thermal",
        "target_failure_mode": "Thermal Dissipation",
        "nominal": {
            "air_temp_c": 27.6,
            "process_temp_c": 38.1,
            "rpm": 1610.0,
            "torque_nm": 40.0,
            "vibration_mms": 2.8,
            "tool_wear_min": 88.0,
            "pressure_bar": 7.1,
        },
    },
    {
        "code": "PMP-04",
        "name": "Grundfos CR95 Coolant Pump",
        "machine_type": "Centrifugal Pump",
        "location": "Cooling Loop · Station 2",
        "manufacturer": "Grundfos",
        "installed_year": 2023,
        "scenario": "healthy",
        "target_failure_mode": "Bearing/Vibration",
        "nominal": {
            "air_temp_c": 24.9,
            "process_temp_c": 35.6,
            "rpm": 1640.0,
            "torque_nm": 34.5,
            "vibration_mms": 2.1,
            "tool_wear_min": 52.0,
            "pressure_bar": 6.8,
        },
    },
    {
        "code": "MTR-05",
        "name": "Siemens 1LE1 Induction Motor",
        "machine_type": "Induction Motor",
        "location": "Assembly Line 2 Drive",
        "manufacturer": "Siemens",
        "installed_year": 2020,
        "scenario": "watch_bearing",
        "target_failure_mode": "Bearing/Vibration",
        "nominal": {
            "air_temp_c": 26.4,
            "process_temp_c": 36.9,
            "rpm": 1520.0,
            "torque_nm": 41.2,
            "vibration_mms": 2.7,
            "tool_wear_min": 79.0,
            "pressure_bar": 5.9,
        },
    },
    {
        "code": "CNV-06",
        "name": "SEW Eurodrive Conveyor Drive",
        "machine_type": "Conveyor Drive",
        "location": "Packaging Hall · East",
        "manufacturer": "SEW-Eurodrive",
        "installed_year": 2022,
        "scenario": "healthy",
        "target_failure_mode": "Power Failure",
        "nominal": {
            "air_temp_c": 25.5,
            "process_temp_c": 36.1,
            "rpm": 1495.0,
            "torque_nm": 36.8,
            "vibration_mms": 2.4,
            "tool_wear_min": 61.0,
            "pressure_bar": 5.6,
        },
    },
    {
        "code": "INJ-07",
        "name": "Engel Victory 200 Molder",
        "machine_type": "Injection Molder",
        "location": "Bay C · Molding Cell",
        "manufacturer": "Engel Austria",
        "installed_year": 2019,
        "scenario": "critical_wear",
        "target_failure_mode": "Tool Wear",
        "nominal": {
            "air_temp_c": 27.2,
            "process_temp_c": 37.8,
            "rpm": 1470.0,
            "torque_nm": 44.0,
            "vibration_mms": 2.9,
            "tool_wear_min": 112.0,
            "pressure_bar": 7.4,
        },
    },
]


def generate_training_dataset(n_samples: int = 4000, seed: int = 42) -> pd.DataFrame:
    """Generate a realistic, physics-grounded industrial predictive maintenance dataset.

    Classes:
      - Healthy (~82%)
      - Thermal Dissipation
      - Overstrain
      - Power Failure
      - Tool Wear
      - Bearing/Vibration
    Mild boundary noise is intentionally included so evaluation metrics reflect
    real-world sensor overlap instead of artificial 1.000 perfection.
    """
    rng = np.random.default_rng(seed)

    # Healthy operating base distribution
    air_temp = rng.normal(26.5, 2.0, n_samples)
    process_temp = air_temp + rng.normal(10.5, 0.85, n_samples)
    rpm = np.clip(rng.normal(1540.0, 175.0, n_samples), 1020.0, 2650.0)
    # Inverse physical relationship between speed and torque (~6.2 kW nominal mechanical power)
    torque = np.clip(6200.0 / (rpm * 2.0 * np.pi / 60.0) + rng.normal(0.0, 5.2, n_samples), 14.0, 88.0)
    vibration = np.clip(2.35 + 0.012 * np.maximum(torque - 35.0, 0.0) + rng.normal(0.0, 0.65, n_samples), 0.7, 13.5)
    tool_wear = np.clip(rng.uniform(5.0, 245.0, n_samples), 0.0, 275.0)
    pressure = np.clip(6.2 + 0.03 * (torque - 38.0) + rng.normal(0.0, 0.75, n_samples), 2.5, 13.5)

    failure_mode = np.array(["Healthy"] * n_samples, dtype=object)

    # Inject explicit realistic failure clusters for strong separability + subtle borderline cases
    n_fail_per_mode = int(n_samples * 0.032)  # ~16% total failures across 5 modes
    indices = rng.permutation(n_samples)
    cursor = 0

    def take_slice(count: int) -> np.ndarray:
        nonlocal cursor
        sl = indices[cursor : cursor + count]
        cursor += count
        return sl

    # 1. Thermal Dissipation: high ambient temp, narrow delta T, lower RPM
    idx = take_slice(n_fail_per_mode)
    air_temp[idx] = rng.uniform(31.0, 36.8, len(idx))
    process_temp[idx] = air_temp[idx] + rng.uniform(5.2, 8.2, len(idx))
    rpm[idx] = rng.uniform(1160.0, 1390.0, len(idx))
    torque[idx] = rng.uniform(40.0, 56.0, len(idx))
    vibration[idx] = rng.uniform(3.2, 5.6, len(idx))
    failure_mode[idx] = "Thermal Dissipation"

    # 2. Overstrain: high torque * tool wear product
    idx = take_slice(n_fail_per_mode)
    torque[idx] = rng.uniform(56.0, 79.0, len(idx))
    tool_wear[idx] = rng.uniform(165.0, 240.0, len(idx))
    rpm[idx] = rng.uniform(1120.0, 1380.0, len(idx))
    pressure[idx] = rng.uniform(7.8, 10.6, len(idx))
    vibration[idx] = rng.uniform(4.2, 6.8, len(idx))
    failure_mode[idx] = "Overstrain"

    # 3. Power Failure: extreme high or low mechanical power (torque * rpm)
    idx = take_slice(n_fail_per_mode)
    half = len(idx) // 2
    hi, lo = idx[:half], idx[half:]
    rpm[hi] = rng.uniform(2050.0, 2600.0, len(hi))
    torque[hi] = rng.uniform(54.0, 76.0, len(hi))
    pressure[hi] = rng.uniform(8.2, 11.4, len(hi))
    rpm[lo] = rng.uniform(1040.0, 1230.0, len(lo))
    torque[lo] = rng.uniform(14.0, 23.0, len(lo))
    pressure[lo] = rng.uniform(2.8, 4.4, len(lo))
    failure_mode[idx] = "Power Failure"

    # 4. Tool Wear: end-of-life wear with mild torque/vib rise
    idx = take_slice(n_fail_per_mode)
    tool_wear[idx] = rng.uniform(202.0, 268.0, len(idx))
    torque[idx] = rng.uniform(42.0, 61.0, len(idx))
    vibration[idx] = rng.uniform(3.9, 6.2, len(idx))
    failure_mode[idx] = "Tool Wear"

    # 5. Bearing/Vibration: severe vibration + pressure oscillation
    idx = take_slice(n_fail_per_mode)
    vibration[idx] = rng.uniform(6.4, 12.2, len(idx))
    pressure[idx] = np.clip(rng.normal(8.8, 1.3, len(idx)), 3.0, 13.0)
    process_temp[idx] = air_temp[idx] + rng.uniform(11.4, 14.5, len(idx))
    torque[idx] = rng.uniform(45.0, 66.0, len(idx))
    failure_mode[idx] = "Bearing/Vibration"

    # Add realistic borderline label flips (~1.8% healthy -> watch/borderline noise)
    noise_idx = rng.choice(indices[cursor:], size=int(n_samples * 0.015), replace=False)
    for ni in noise_idx:
        if tool_wear[ni] > 185:
            failure_mode[ni] = "Tool Wear"
        elif vibration[ni] > 4.4:
            failure_mode[ni] = "Bearing/Vibration"
        elif (process_temp[ni] - air_temp[ni]) < 8.9:
            failure_mode[ni] = "Thermal Dissipation"

    # Keep healthy readings clean of extreme failure regions so IsolationForest learns tight healthy envelope
    healthy_mask = failure_mode == "Healthy"
    tool_wear[healthy_mask] = np.minimum(tool_wear[healthy_mask], 195.0)
    vibration[healthy_mask] = np.minimum(vibration[healthy_mask], 4.8)
    torque[healthy_mask] = np.clip(torque[healthy_mask], 22.0, 56.0)
    temp_delta = process_temp - air_temp
    adjust_td = healthy_mask & (temp_delta < 8.6)
    process_temp[adjust_td] = air_temp[adjust_td] + rng.uniform(9.0, 11.4, int(adjust_td.sum()))

    # Slight sensor jitter
    air_temp = np.round(air_temp + rng.normal(0, 0.25, n_samples), 2)
    process_temp = np.round(process_temp + rng.normal(0, 0.25, n_samples), 2)
    rpm = np.round(rpm + rng.normal(0, 14.0, n_samples), 1)
    torque = np.round(torque + rng.normal(0, 0.9, n_samples), 2)
    vibration = np.round(np.clip(vibration + rng.normal(0, 0.18, n_samples), 0.5, 14.0), 2)
    tool_wear = np.round(np.clip(tool_wear + rng.normal(0, 2.0, n_samples), 0.0, 280.0), 1)
    pressure = np.round(np.clip(pressure + rng.normal(0, 0.15, n_samples), 2.0, 14.0), 2)

    df = pd.DataFrame(
        {
            "air_temp_c": air_temp,
            "process_temp_c": process_temp,
            "rpm": rpm,
            "torque_nm": torque,
            "vibration_mms": vibration,
            "tool_wear_min": tool_wear,
            "pressure_bar": pressure,
            "failure_mode": failure_mode,
        }
    )
    df["failure"] = (df["failure_mode"] != "Healthy").astype(int)
    return df


def generate_machine_history(
    profile: dict[str, Any], n_points: int = 48, seed: int = 100
) -> list[dict[str, Any]]:
    """Generate realistic hourly sensor telemetry history for a fleet machine."""
    rng = np.random.default_rng(seed)
    nom = profile["nominal"]
    scenario = profile["scenario"]
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows: list[dict[str, Any]] = []

    for i in range(n_points):
        t = i / max(n_points - 1, 1)  # 0..1 from oldest to newest
        ts = now - timedelta(hours=(n_points - 1 - i))
        diurnal = np.sin(2.0 * np.pi * i / 24.0)

        air = nom["air_temp_c"] + 0.9 * diurnal + rng.normal(0, 0.35)
        proc = nom["process_temp_c"] + 0.9 * diurnal + rng.normal(0, 0.35)
        rpm = nom["rpm"] + 35.0 * np.cos(2.0 * np.pi * i / 18.0) + rng.normal(0, 22.0)
        torque = nom["torque_nm"] + rng.normal(0, 1.4)
        vib = nom["vibration_mms"] + rng.normal(0, 0.22)
        wear = nom["tool_wear_min"] + i * 0.55 + rng.normal(0, 1.2)
        pressure = nom["pressure_bar"] + rng.normal(0, 0.22)

        if scenario == "watch_overstrain":
            # Mild gradual overstrain trend so asset sits in WATCH (50-74) band
            ramp = max(0.0, (t - 0.65) / 0.35)
            torque += ramp * 11.5
            wear += ramp * 42.0
            pressure += ramp * 1.1
            vib += ramp * 1.2
            rpm -= ramp * 85.0
            if i == n_points - 5:
                torque += 4.0
                vib += 0.8

        elif scenario == "watch_bearing":
            # Emerging vibration signature in WATCH (50-74) band
            ramp = max(0.0, (t - 0.60) / 0.40)
            vib += ramp * 1.55
            pressure += ramp * 0.6
            proc += ramp * 0.9
            if i == n_points - 7:
                vib += 0.9

        elif scenario == "critical_thermal":
            # Active cooling degradation
            ramp = max(0.0, (t - 0.35) / 0.65)
            air += ramp * 7.8
            proc += ramp * 3.4  # temp delta compresses below 8°C!
            rpm -= ramp * 280.0
            torque += ramp * 11.0
            vib += ramp * 2.1
            pressure += ramp * 1.3

        elif scenario == "critical_wear":
            # End-of-life screw/tool wear + overstrain
            ramp = max(0.0, (t - 0.30) / 0.70)
            wear += ramp * 115.0
            torque += ramp * 25.0
            vib += ramp * 3.6
            pressure += ramp * 2.2
            rpm -= ramp * 210.0

        rows.append(
            {
                "recorded_at": ts,
                "air_temp_c": round(float(np.clip(air, 18.0, 42.0)), 2),
                "process_temp_c": round(float(np.clip(proc, 28.0, 52.0)), 2),
                "rpm": round(float(np.clip(rpm, 950.0, 2800.0)), 1),
                "torque_nm": round(float(np.clip(torque, 12.0, 95.0)), 2),
                "vibration_mms": round(float(np.clip(vib, 0.5, 14.0)), 2),
                "tool_wear_min": round(float(np.clip(wear, 0.0, 280.0)), 1),
                "pressure_bar": round(float(np.clip(pressure, 2.0, 14.0)), 2),
                "source": "seeded",
            }
        )

    return rows


def generate_degradation_step(
    nominal: dict[str, float],
    target_failure_mode: str,
    step: int,
    seed: int | None = None,
) -> dict[str, float]:
    """Produce the next degraded telemetry sample for 1-click Degradation Replay."""
    rng = np.random.default_rng(seed if seed is not None else 500 + step * 17)
    s = max(1, step)
    p = min(s / 10.0, 1.35)  # Reaches severe failure around step 8-10

    air = nominal["air_temp_c"] + rng.normal(0, 0.25)
    proc = nominal["process_temp_c"] + rng.normal(0, 0.25)
    rpm = nominal["rpm"] + rng.normal(0, 18.0)
    torque = nominal["torque_nm"] + rng.normal(0, 1.1)
    vib = nominal["vibration_mms"] + rng.normal(0, 0.18)
    wear = nominal["tool_wear_min"] + s * 6.5 + rng.normal(0, 1.5)
    pressure = nominal["pressure_bar"] + rng.normal(0, 0.18)

    if target_failure_mode == "Thermal Dissipation":
        air += p * 9.0
        proc += p * 4.5  # compresses delta T sharply
        rpm -= p * 310.0
        torque += p * 14.0
        vib += p * 2.8
        pressure += p * 1.6
    elif target_failure_mode == "Overstrain":
        torque += p * 31.0
        wear += p * 105.0
        rpm -= p * 260.0
        vib += p * 3.4
        pressure += p * 2.8
    elif target_failure_mode == "Power Failure":
        rpm += p * 820.0
        torque += p * 28.0
        pressure += p * 3.5
        vib += p * 3.2
    elif target_failure_mode == "Tool Wear":
        wear += p * 145.0
        torque += p * 19.0
        vib += p * 3.1
        pressure += p * 1.7
    else:  # Bearing/Vibration
        vib += p * 6.9
        pressure += p * 2.8
        proc += p * 3.4
        torque += p * 15.0

    # Ensure crisp raw feature dict
    return {
        "air_temp_c": round(float(np.clip(air, 18.0, 42.0)), 2),
        "process_temp_c": round(float(np.clip(proc, 28.0, 52.0)), 2),
        "rpm": round(float(np.clip(rpm, 950.0, 2800.0)), 1),
        "torque_nm": round(float(np.clip(torque, 12.0, 95.0)), 2),
        "vibration_mms": round(float(np.clip(vib, 0.5, 14.0)), 2),
        "tool_wear_min": round(float(np.clip(wear, 0.0, 280.0)), 1),
        "pressure_bar": round(float(np.clip(pressure, 2.0, 14.0)), 2),
    }


def get_sample_csv_rows() -> list[dict[str, Any]]:
    """Sample CSV rows for the downloadable template demonstrating healthy & fault cases."""
    return [
        {"air_temp_c": 25.6, "process_temp_c": 36.2, "rpm": 1545, "torque_nm": 37.8, "vibration_mms": 2.2, "tool_wear_min": 58, "pressure_bar": 6.1},
        {"air_temp_c": 26.2, "process_temp_c": 36.9, "rpm": 1520, "torque_nm": 41.0, "vibration_mms": 2.8, "tool_wear_min": 84, "pressure_bar": 6.4},
        {"air_temp_c": 34.8, "process_temp_c": 41.5, "rpm": 1245, "torque_nm": 51.2, "vibration_mms": 4.9, "tool_wear_min": 115, "pressure_bar": 7.2},
        {"air_temp_c": 27.1, "process_temp_c": 38.0, "rpm": 1210, "torque_nm": 69.5, "vibration_mms": 5.8, "tool_wear_min": 212, "pressure_bar": 9.4},
        {"air_temp_c": 27.4, "process_temp_c": 40.2, "rpm": 1490, "torque_nm": 54.0, "vibration_mms": 9.6, "tool_wear_min": 136, "pressure_bar": 9.8},
        {"air_temp_c": 26.0, "process_temp_c": 36.5, "rpm": 2380, "torque_nm": 66.2, "vibration_mms": 5.1, "tool_wear_min": 92, "pressure_bar": 9.9},
        {"air_temp_c": 25.9, "process_temp_c": 36.4, "rpm": 1510, "torque_nm": 48.0, "vibration_mms": 4.6, "tool_wear_min": 244, "pressure_bar": 7.1},
    ]
