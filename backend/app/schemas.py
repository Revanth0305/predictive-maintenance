from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SensorInput(BaseModel):
    air_temp_c: float = Field(..., ge=-10.0, le=80.0, description="Ambient air temperature (°C)")
    process_temp_c: float = Field(..., ge=-10.0, le=120.0, description="Process temperature (°C)")
    rpm: float = Field(..., ge=100.0, le=10000.0, description="Rotational speed (RPM)")
    torque_nm: float = Field(..., ge=1.0, le=300.0, description="Torque (Nm)")
    vibration_mms: float = Field(..., ge=0.0, le=50.0, description="RMS vibration velocity (mm/s)")
    tool_wear_min: float = Field(..., ge=0.0, le=600.0, description="Cumulative tool wear (minutes)")
    pressure_bar: float = Field(..., ge=0.1, le=50.0, description="Operating pressure (bar)")


class PredictRequest(SensorInput):
    machine_id: int | None = None
    threshold: float | None = Field(default=None, ge=0.05, le=0.95)


class AlertUpdateRequest(BaseModel):
    status: Literal["OPEN", "ACKNOWLEDGED", "SCHEDULED", "RESOLVED"] | None = None
    technician_notes: str | None = Field(default=None, max_length=2000)
    assigned_to: str | None = Field(default=None, max_length=80)
    scheduled_for: datetime | None = None
    actor: str = Field(default="Maintenance Lead", max_length=80)
    note: str | None = Field(default=None, max_length=500)


class RetrainRequest(BaseModel):
    algorithm: Literal["random_forest", "gradient_boosting"] = "random_forest"
    n_samples: int = Field(default=4000, ge=1200, le=12000)
    seed: int = Field(default=42, ge=1, le=999999)
    notes: str = Field(default="", max_length=300)


class ThresholdUpdateRequest(BaseModel):
    threshold: float = Field(..., ge=0.05, le=0.95)
