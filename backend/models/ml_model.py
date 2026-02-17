"""
Layer 2: Machine Learning model (scikit-learn GradientBoostingClassifier).

Trained on historical NBA game data using TimeSeriesSplit to prevent future leakage.
Persisted as model.pkl + scaler.pkl in ml_artifacts/.
"""

import logging
import os
from pathlib import Path
from typing import Optional

import joblib
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.preprocessing import StandardScaler

from backend.config import settings

logger = logging.getLogger(__name__)

# Module-level singletons
_model: Optional[GradientBoostingClassifier] = None
_scaler: Optional[StandardScaler] = None
_feature_importances: Optional[dict[str, float]] = None
_trained_at: Optional[str] = None
_model_accuracy: float = 0.0


def _artifact_path(filename: str) -> Path:
    return Path(settings.ml_artifacts_dir) / filename


def load_model() -> bool:
    """
    Load model and scaler from disk. Returns True if successful, False if not found.
    Call this at app startup.
    """
    global _model, _scaler, _feature_importances, _trained_at, _model_accuracy

    model_path = _artifact_path("model.pkl")
    scaler_path = _artifact_path("scaler.pkl")
    meta_path = _artifact_path("model_meta.pkl")

    if not model_path.exists() or not scaler_path.exists():
        logger.warning(
            "ML model artifacts not found. "
            "Run scripts/train_model.py to train the model. "
            "Falling back to statistical-only predictions."
        )
        return False

    try:
        _model = joblib.load(model_path)
        _scaler = joblib.load(scaler_path)

        if meta_path.exists():
            meta = joblib.load(meta_path)
            _feature_importances = meta.get("feature_importances")
            _trained_at = meta.get("trained_at")
            _model_accuracy = meta.get("accuracy", 0.0)

        logger.info(
            f"ML model loaded. Accuracy: {_model_accuracy:.1%}, "
            f"trained at: {_trained_at or 'unknown'}"
        )
        return True

    except Exception as exc:
        logger.error(f"Failed to load ML model: {exc}")
        return False


def is_loaded() -> bool:
    return _model is not None and _scaler is not None


def predict_proba(feature_vector: np.ndarray) -> float:
    """
    Predict home team win probability given a feature vector.
    Returns a float in [0, 1].
    Falls back to 0.5 if model not loaded.
    """
    if not is_loaded():
        return 0.5

    try:
        X = feature_vector.reshape(1, -1)
        X_scaled = _scaler.transform(X)
        proba = _model.predict_proba(X_scaled)[0]
        # proba[1] = probability of class 1 = home team wins
        return float(proba[1])
    except Exception as exc:
        logger.error(f"ML prediction failed: {exc}")
        return 0.5


def get_model_info() -> dict:
    return {
        "model_type": type(_model).__name__ if _model else "Not loaded",
        "trained_at": _trained_at,
        "accuracy": _model_accuracy,
        "feature_count": len(_feature_importances) if _feature_importances else 0,
        "feature_importances": _feature_importances or {},
        "loaded": is_loaded(),
    }


def train_and_save(
    X: np.ndarray,
    y: np.ndarray,
    feature_names: list[str],
    trained_at: str,
) -> dict:
    """
    Train the model and save artifacts to disk.
    Uses TimeSeriesSplit — assumes data is sorted chronologically.
    Returns training metadata.
    """
    from sklearn.model_selection import TimeSeriesSplit, cross_val_score
    from datetime import datetime

    logger.info(f"Training on {len(X)} samples with {X.shape[1]} features...")

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = GradientBoostingClassifier(
        n_estimators=200,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.8,
        min_samples_leaf=20,
        random_state=42,
    )

    # Cross-validate with time-series split (no data leakage)
    tscv = TimeSeriesSplit(n_splits=5)
    cv_scores = cross_val_score(model, X_scaled, y, cv=tscv, scoring="accuracy")
    accuracy = float(cv_scores.mean())
    logger.info(f"CV accuracy: {accuracy:.1%} ± {cv_scores.std():.1%}")

    # Train on full dataset
    model.fit(X_scaled, y)

    # Feature importances
    importances = {
        name: float(imp)
        for name, imp in zip(feature_names, model.feature_importances_)
    }
    top_features = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:5]
    logger.info(f"Top features: {top_features}")

    # Save artifacts
    artifacts_dir = Path(settings.ml_artifacts_dir)
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    joblib.dump(model, artifacts_dir / "model.pkl")
    joblib.dump(scaler, artifacts_dir / "scaler.pkl")
    joblib.dump(
        {
            "feature_importances": importances,
            "trained_at": trained_at,
            "accuracy": accuracy,
            "n_samples": len(X),
            "feature_names": feature_names,
        },
        artifacts_dir / "model_meta.pkl",
    )

    logger.info("Model artifacts saved.")
    return {"accuracy": accuracy, "n_samples": len(X), "cv_scores": cv_scores.tolist()}
