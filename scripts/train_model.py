#!/usr/bin/env python3
"""
Train the ML prediction model from historical game data.

Reads historical_games.csv (created by seed_historical.py),
trains a GradientBoostingClassifier, and saves model.pkl + scaler.pkl.

Usage:
    python3 scripts/train_model.py
"""

import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.config import settings
from backend.data.cache import init_cache
from backend.models.training_data import load_training_data
from backend.models.ml_model import train_and_save

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def main():
    init_cache(settings.cache_dir)

    logger.info("Loading historical training data...")
    try:
        X, y, feature_names = load_training_data()
    except FileNotFoundError as exc:
        logger.error(str(exc))
        sys.exit(1)

    logger.info(f"Training on {len(X)} games ({y.sum()} home wins, {len(y) - y.sum()} away wins)")
    logger.info(f"Home win rate: {y.mean():.1%}")

    trained_at = datetime.now(timezone.utc).isoformat()
    result = train_and_save(X, y, feature_names, trained_at)

    logger.info(f"\n{'='*40}")
    logger.info("Training complete!")
    logger.info(f"  CV Accuracy:  {result['accuracy']:.1%}")
    logger.info(f"  Samples:      {result['n_samples']}")
    logger.info(f"  CV Scores:    {[f'{s:.3f}' for s in result['cv_scores']]}")
    logger.info(f"  Artifacts:    {settings.ml_artifacts_dir}/")
    logger.info(f"{'='*40}")
    logger.info("\nNext step: uvicorn backend.main:app --reload --port 8000")


if __name__ == "__main__":
    main()
