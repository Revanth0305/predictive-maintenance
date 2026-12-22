from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from app.config import DEFAULT_ALERT_THRESHOLD, MODEL_DIR
from app.ml.features import (
    DEFAULT_FLEET_BASELINE,
    FAILURE_MODES,
    FEATURE_META,
    MODEL_FEATURES,
    RAW_FEATURES,
    RECOMMENDED_ACTIONS,
    engineer_features_df,
    engineer_features_dict,
)
from app.ml.synthetic_data import generate_training_dataset

SUPPORTED_ALGORITHMS = {
    "random_forest": "RandomForestClassifier",
    "gradient_boosting": "GradientBoostingClassifier",
}

ACTIVE_POINTER_FILE = MODEL_DIR / "active.json"


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(value)))


def _status_from_health(health_score: float) -> str:
    if health_score >= 75.0:
        return "HEALTHY"
    if health_score >= 50.0:
        return "WATCH"
    return "CRITICAL"


def _downsample_curve(xs: np.ndarray, ys: np.ndarray, max_points: int = 36) -> list[dict[str, float]]:
    if len(xs) <= max_points:
        idxs = np.arange(len(xs))
    else:
        idxs = np.linspace(0, len(xs) - 1, max_points, dtype=int)
    return [{"x": round(float(xs[i]), 4), "y": round(float(ys[i]), 4)} for i in idxs]


class DualModelPipeline:
    """Thread-safe dual-model ML engine (supervised failure + unsupervised anomaly)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.bundle: dict[str, Any] | None = None
        self.threshold: float = DEFAULT_ALERT_THRESHOLD

    @property
    def is_loaded(self) -> bool:
        return self.bundle is not None

    def get_active_version(self) -> str:
        with self._lock:
            return self.bundle["version"] if self.bundle else "untrained"

    def get_threshold(self) -> float:
        with self._lock:
            return float(self.threshold)

    def set_threshold(self, threshold: float) -> float:
        with self._lock:
            self.threshold = round(_clamp(threshold, 0.05, 0.95), 2)
            self._persist_pointer()
            return self.threshold

    def _persist_pointer(self) -> None:
        if not self.bundle:
            return
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        ACTIVE_POINTER_FILE.write_text(
            json.dumps(
                {
                    "version": self.bundle["version"],
                    "artifact_path": self.bundle["artifact_path"],
                    "threshold": self.threshold,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def load_or_train(self) -> dict[str, Any]:
        with self._lock:
            if ACTIVE_POINTER_FILE.exists():
                try:
                    pointer = json.loads(ACTIVE_POINTER_FILE.read_text(encoding="utf-8"))
                    artifact_path = Path(pointer["artifact_path"])
                    if not artifact_path.exists():
                        artifact_path = MODEL_DIR / artifact_path.name
                    if artifact_path.exists():
                        self.bundle = joblib.load(artifact_path)
                        self.threshold = float(pointer.get("threshold", DEFAULT_ALERT_THRESHOLD))
                        return self.bundle["metrics"]
                except Exception:
                    pass
            return self.train(algorithm="random_forest", n_samples=4000, seed=42, notes="Initial bootstrap training")

    def train(
        self,
        algorithm: str = "random_forest",
        n_samples: int = 4000,
        seed: int = 42,
        notes: str = "",
    ) -> dict[str, Any]:
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"Unsupported algorithm '{algorithm}'. Choose from: {list(SUPPORTED_ALGORITHMS)}")

        n_samples = int(max(1200, min(12000, n_samples)))
        df = generate_training_dataset(n_samples=n_samples, seed=seed)
        X = engineer_features_df(df)
        y_bin = df["failure"].values
        y_mode = df["failure_mode"].values

        X_train, X_test, y_bin_train, y_bin_test, y_mode_train, y_mode_test = train_test_split(
            X, y_bin, y_mode, test_size=0.22, random_state=seed, stratify=y_mode
        )

        # 1. Binary Failure Classifier
        if algorithm == "random_forest":
            binary_clf = RandomForestClassifier(
                n_estimators=220,
                max_depth=12,
                min_samples_leaf=3,
                class_weight="balanced_subsample",
                random_state=seed,
                n_jobs=-1,
            )
        else:
            binary_clf = GradientBoostingClassifier(
                n_estimators=160,
                learning_rate=0.07,
                max_depth=4,
                subsample=0.85,
                random_state=seed,
            )
        binary_clf.fit(X_train, y_bin_train)

        # 2. Multi-class Failure Mode Classifier (gives mode distribution for every reading)
        mode_clf = RandomForestClassifier(
            n_estimators=180,
            max_depth=12,
            min_samples_leaf=2,
            class_weight="balanced_subsample",
            random_state=seed + 7,
            n_jobs=-1,
        )
        mode_clf.fit(X_train, y_mode_train)

        # 3. Unsupervised Anomaly Detector (IsolationForest fit ONLY on healthy training samples)
        healthy_mask_train = y_bin_train == 0
        scaler = StandardScaler()
        X_healthy_scaled = scaler.fit_transform(X_train[healthy_mask_train])
        iso_forest = IsolationForest(
            n_estimators=180,
            contamination=0.04,
            max_samples="auto",
            random_state=seed,
            n_jobs=-1,
        )
        iso_forest.fit(X_healthy_scaled)

        # Calibrate IsolationForest decision scores (lower = more anomalous) -> anomaly_score in [0, 1]
        healthy_raw_scores = -iso_forest.decision_function(X_healthy_scaled)
        iso_low = float(np.percentile(healthy_raw_scores, 20))
        iso_high = float(np.percentile(healthy_raw_scores, 99) + 0.14)
        iso_threshold_raw = 0.0  # decision_function == 0 is IsolationForest boundary

        # Compute evaluation metrics on held-out test set
        y_proba = binary_clf.predict_proba(X_test)[:, 1]
        default_thr = 0.50
        y_pred = (y_proba >= default_thr).astype(int)

        roc_auc = float(roc_auc_score(y_bin_test, y_proba))
        precision = float(precision_score(y_bin_test, y_pred, zero_division=0))
        recall = float(recall_score(y_bin_test, y_pred, zero_division=0))
        f1 = float(f1_score(y_bin_test, y_pred, zero_division=0))
        accuracy = float(accuracy_score(y_bin_test, y_pred))
        tn, fp, fn, tp = [int(v) for v in confusion_matrix(y_bin_test, y_pred).ravel()]

        fpr, tpr, _ = roc_curve(y_bin_test, y_proba)
        prec_curve, rec_curve, _ = precision_recall_curve(y_bin_test, y_proba)

        # Threshold tradeoff sweep (0.10 to 0.90)
        threshold_metrics: list[dict[str, Any]] = []
        for thr in np.arange(0.10, 0.91, 0.05):
            thr_f = round(float(thr), 2)
            pred_t = (y_proba >= thr_f).astype(int)
            t_tn, t_fp, t_fn, t_tp = [int(v) for v in confusion_matrix(y_bin_test, pred_t).ravel()]
            threshold_metrics.append(
                {
                    "threshold": thr_f,
                    "precision": round(float(precision_score(y_bin_test, pred_t, zero_division=0)), 4),
                    "recall": round(float(recall_score(y_bin_test, pred_t, zero_division=0)), 4),
                    "f1": round(float(f1_score(y_bin_test, pred_t, zero_division=0)), 4),
                    "accuracy": round(float(accuracy_score(y_bin_test, pred_t)), 4),
                    "tn": t_tn,
                    "fp": t_fp,
                    "fn": t_fn,
                    "tp": t_tp,
                }
            )

        # Feature importances (normalized 0..1)
        raw_imp = binary_clf.feature_importances_
        imp_map = {feat: float(val) for feat, val in zip(MODEL_FEATURES, raw_imp)}
        feature_importance = sorted(
            [
                {
                    "feature": feat,
                    "label": FEATURE_META[feat]["label"],
                    "kind": FEATURE_META[feat]["kind"],
                    "importance": round(val, 4),
                }
                for feat, val in imp_map.items()
            ],
            key=lambda x: x["importance"],
            reverse=True,
        )

        # Multi-class failure mode evaluation
        mode_pred = mode_clf.predict(X_test)
        failure_mode_metrics: list[dict[str, Any]] = []
        for mode in FAILURE_MODES:
            support = int(np.sum(y_mode_test == mode))
            if support == 0:
                continue
            y_m_true = (y_mode_test == mode).astype(int)
            y_m_pred = (mode_pred == mode).astype(int)
            failure_mode_metrics.append(
                {
                    "mode": mode,
                    "precision": round(float(precision_score(y_m_true, y_m_pred, zero_division=0)), 4),
                    "recall": round(float(recall_score(y_m_true, y_m_pred, zero_division=0)), 4),
                    "f1": round(float(f1_score(y_m_true, y_m_pred, zero_division=0)), 4),
                    "support": support,
                }
            )

        # IsolationForest test separation stats
        X_test_scaled = scaler.transform(X_test)
        test_raw_iso = -iso_forest.decision_function(X_test_scaled)
        test_anom_flag = iso_forest.predict(X_test_scaled) == -1
        healthy_test = y_bin_test == 0
        fail_test = y_bin_test == 1
        isolation_stats = {
            "healthy_mean_score": round(float(np.mean(self._normalize_iso(test_raw_iso[healthy_test], iso_low, iso_high))), 4),
            "failure_mean_score": round(float(np.mean(self._normalize_iso(test_raw_iso[fail_test], iso_low, iso_high))), 4),
            "healthy_flagged_rate": round(float(np.mean(test_anom_flag[healthy_test])), 4),
            "failure_flagged_rate": round(float(np.mean(test_anom_flag[fail_test])), 4),
            "total_test_anomalies": int(np.sum(test_anom_flag)),
        }

        # Fleet healthy baseline stats from training healthy subset
        baseline_stats: dict[str, dict[str, float]] = {}
        X_healthy_train_df = X_train[healthy_mask_train]
        for col in MODEL_FEATURES:
            baseline_stats[col] = {
                "mean": round(float(np.mean(X_healthy_train_df[col].values)), 4),
                "std": round(max(float(np.std(X_healthy_train_df[col].values)), 1e-4), 4),
            }

        now = datetime.now(timezone.utc)
        version = f"v{now.strftime('%Y%m%d-%H%M%S')}-{algorithm[:2]}"
        artifact_path = MODEL_DIR / f"pulseguard_{version}.joblib"

        metrics = {
            "version": version,
            "algorithm": SUPPORTED_ALGORITHMS[algorithm],
            "algorithm_key": algorithm,
            "trained_at": now.isoformat(),
            "n_samples": int(n_samples),
            "n_train": int(len(X_train)),
            "n_test": int(len(X_test)),
            "positive_rate": round(float(np.mean(y_bin)), 4),
            "default_threshold": default_thr,
            "roc_auc": round(roc_auc, 4),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "accuracy": round(accuracy, 4),
            "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
            "roc_curve": _downsample_curve(fpr, tpr, max_points=36),
            "pr_curve": _downsample_curve(rec_curve[::-1], prec_curve[::-1], max_points=36),
            "threshold_metrics": threshold_metrics,
            "feature_importance": feature_importance,
            "failure_mode_metrics": failure_mode_metrics,
            "isolation_stats": isolation_stats,
            "artifact_path": str(artifact_path),
            "notes": notes or f"Trained {SUPPORTED_ALGORITHMS[algorithm]} on {n_samples} samples (seed={seed})",
        }

        bundle = {
            "version": version,
            "algorithm": SUPPORTED_ALGORITHMS[algorithm],
            "artifact_path": str(artifact_path),
            "binary_clf": binary_clf,
            "mode_clf": mode_clf,
            "mode_classes": [str(c) for c in mode_clf.classes_],
            "scaler": scaler,
            "iso_forest": iso_forest,
            "iso_low": iso_low,
            "iso_high": iso_high,
            "iso_threshold_raw": iso_threshold_raw,
            "feature_importance_map": imp_map,
            "baseline_stats": baseline_stats,
            "metrics": metrics,
        }

        with self._lock:
            MODEL_DIR.mkdir(parents=True, exist_ok=True)
            joblib.dump(bundle, artifact_path)
            self.bundle = bundle
            self._persist_pointer()
            return metrics

    @staticmethod
    def _normalize_iso(raw_scores: np.ndarray, iso_low: float, iso_high: float) -> np.ndarray:
        span = max(iso_high - iso_low, 1e-4)
        return np.clip((raw_scores - iso_low) / span, 0.0, 1.0)

    def _compute_drivers(
        self,
        feat_dict: dict[str, float],
        baseline: dict[str, dict[str, float]],
        top_k: int = 4,
    ) -> tuple[list[dict[str, Any]], float]:
        imp_map = self.bundle["feature_importance_map"]
        drivers: list[dict[str, Any]] = []
        weighted_drift_num = 0.0
        weighted_drift_den = 0.0

        for feat in RAW_FEATURES + ["temp_delta_c", "strain_index", "mechanical_power_kw"]:
            stats = baseline.get(feat) or DEFAULT_FLEET_BASELINE[feat]
            mean = float(stats["mean"])
            std = max(float(stats["std"]), 1e-4)
            val = float(feat_dict[feat])
            z = (val - mean) / std
            imp = float(imp_map.get(feat, 0.05))
            # Contribution weights deviation magnitude with learned model importance
            impact = abs(z) * (0.35 + imp * 4.0)
            weighted_drift_num += min(abs(z) / 4.0, 1.0) * (0.4 + imp)
            weighted_drift_den += (0.4 + imp)

            direction = "above" if z >= 0 else "below"
            meta = FEATURE_META[feat]
            drivers.append(
                {
                    "feature": feat,
                    "label": meta["label"],
                    "unit": meta["unit"],
                    "value": round(val, 2),
                    "baseline_mean": round(mean, 2),
                    "z_score": round(z, 2),
                    "impact": round(impact, 3),
                    "direction": direction,
                    "summary": f"{meta['label']} {'+' if z >= 0 else ''}{z:.1f}σ {direction} baseline",
                    "severity": "critical" if abs(z) >= 2.8 else "warning" if abs(z) >= 1.8 else "normal",
                }
            )

        drivers.sort(key=lambda d: d["impact"], reverse=True)
        drift_score = _clamp(weighted_drift_num / max(weighted_drift_den, 1e-6), 0.0, 1.0)
        return drivers[:top_k], round(drift_score, 4)

    def predict_one(
        self,
        reading: dict[str, Any],
        baseline: dict[str, dict[str, float]] | None = None,
        threshold: float | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if not self.bundle:
                self.load_or_train()
            thr = float(threshold if threshold is not None else self.threshold)
            feat_dict = engineer_features_dict(reading)
            X_df = pd.DataFrame([feat_dict], columns=MODEL_FEATURES)

            fail_prob = float(self.bundle["binary_clf"].predict_proba(X_df)[0, 1])
            mode_probs_arr = self.bundle["mode_clf"].predict_proba(X_df)[0]
            classes = self.bundle["mode_classes"]
            mode_probs = {cls: round(float(p), 4) for cls, p in zip(classes, mode_probs_arr)}

            X_scaled = self.bundle["scaler"].transform(X_df)
            raw_iso = float(-self.bundle["iso_forest"].decision_function(X_scaled)[0])
            anomaly_score = float(
                self._normalize_iso(np.array([raw_iso]), self.bundle["iso_low"], self.bundle["iso_high"])[0]
            )
            is_anomaly = bool(self.bundle["iso_forest"].predict(X_scaled)[0] == -1 or anomaly_score >= 0.62)

            use_baseline = baseline or self.bundle["baseline_stats"]
            drivers, drift_score = self._compute_drivers(feat_dict, use_baseline, top_k=5)

            # Transparent composite Equipment Health Score (0-100)
            penalty = 60.0 * fail_prob + 25.0 * anomaly_score + 15.0 * drift_score
            health_score = round(max(0.0, min(100.0, 100.0 - penalty)), 1)
            status = _status_from_health(health_score)

            # Determine likely failure mode cleanly
            non_healthy_modes = [(m, p) for m, p in mode_probs.items() if m != "Healthy"]
            top_non_healthy = max(non_healthy_modes, key=lambda x: x[1])[0] if non_healthy_modes else "Bearing/Vibration"
            if fail_prob >= thr or status == "CRITICAL":
                likely_mode = top_non_healthy
            elif is_anomaly or status == "WATCH":
                likely_mode = top_non_healthy
            else:
                likely_mode = "Healthy"

            # Sort mode probabilities for UI display
            mode_breakdown = sorted(
                [{"mode": m, "probability": round(p * 100.0, 1)} for m, p in mode_probs.items()],
                key=lambda x: x["probability"],
                reverse=True,
            )

            return {
                "failure_probability": round(fail_prob, 4),
                "failure_probability_pct": round(fail_prob * 100.0, 1),
                "anomaly_score": round(anomaly_score, 4),
                "is_anomaly": is_anomaly,
                "drift_score": drift_score,
                "health_score": health_score,
                "status": status,
                "predicted_failure_mode": likely_mode,
                "mode_breakdown": mode_breakdown,
                "top_drivers": drivers,
                "recommended_action": RECOMMENDED_ACTIONS.get(likely_mode, RECOMMENDED_ACTIONS["Healthy"]),
                "threshold_used": thr,
                "model_version": self.bundle["version"],
                "temp_delta_c": round(feat_dict["temp_delta_c"], 2),
                "mechanical_power_kw": round(feat_dict["mechanical_power_kw"], 2),
            }

    def predict_batch(
        self,
        df: pd.DataFrame,
        baseline: dict[str, dict[str, float]] | None = None,
        threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        """Vectorized batch scoring for fast CSV ingestion and history seeding."""
        with self._lock:
            if not self.bundle:
                self.load_or_train()
            thr = float(threshold if threshold is not None else self.threshold)
            X_df = engineer_features_df(df)

            fail_probs = self.bundle["binary_clf"].predict_proba(X_df)[:, 1]
            mode_probs_mat = self.bundle["mode_clf"].predict_proba(X_df)
            classes = self.bundle["mode_classes"]
            X_scaled = self.bundle["scaler"].transform(X_df)
            raw_iso = -self.bundle["iso_forest"].decision_function(X_scaled)
            anom_scores = self._normalize_iso(raw_iso, self.bundle["iso_low"], self.bundle["iso_high"])
            anom_flags = (self.bundle["iso_forest"].predict(X_scaled) == -1) | (anom_scores >= 0.62)

            use_baseline = baseline or self.bundle["baseline_stats"]
            results: list[dict[str, Any]] = []

            for i in range(len(X_df)):
                row_dict = X_df.iloc[i].to_dict()
                fp = float(fail_probs[i])
                ascore = float(anom_scores[i])
                is_anom = bool(anom_flags[i])
                drivers, drift_score = self._compute_drivers(row_dict, use_baseline, top_k=4)

                penalty = 60.0 * fp + 25.0 * ascore + 15.0 * drift_score
                health = round(max(0.0, min(100.0, 100.0 - penalty)), 1)
                status = _status_from_health(health)

                mode_probs = {cls: float(p) for cls, p in zip(classes, mode_probs_mat[i])}
                non_healthy = [(m, p) for m, p in mode_probs.items() if m != "Healthy"]
                top_nh = max(non_healthy, key=lambda x: x[1])[0] if non_healthy else "Bearing/Vibration"
                likely_mode = top_nh if (fp >= thr or is_anom or status != "HEALTHY") else "Healthy"

                results.append(
                    {
                        "failure_probability": round(fp, 4),
                        "failure_probability_pct": round(fp * 100.0, 1),
                        "anomaly_score": round(ascore, 4),
                        "is_anomaly": is_anom,
                        "drift_score": drift_score,
                        "health_score": health,
                        "status": status,
                        "predicted_failure_mode": likely_mode,
                        "top_drivers": drivers,
                        "recommended_action": RECOMMENDED_ACTIONS.get(likely_mode, RECOMMENDED_ACTIONS["Healthy"]),
                        "temp_delta_c": round(float(row_dict["temp_delta_c"]), 2),
                        "mechanical_power_kw": round(float(row_dict["mechanical_power_kw"]), 2),
                    }
                )
            return results


pipeline = DualModelPipeline()
