"""
Layer 1: Statistical weighted formula prediction model.

This layer is deterministic and fully explainable. It computes a weighted score
for each team using advanced NBA stats, then converts the score differential
to a win probability via a sigmoid function.
"""

import math
import logging
from dataclasses import dataclass

from backend.data.schemas import NBATeamAdvancedStats

logger = logging.getLogger(__name__)

# Stat weights — must sum to 1.0
STAT_WEIGHTS: dict[str, float] = {
    "net_rating": 0.28,
    "def_rating": 0.20,    # inverted: lower is better
    "efg_pct": 0.14,
    "tov_pct": 0.11,       # inverted: lower is better
    "oreb_pct": 0.07,
    "last10_form": 0.07,
    "home_away_split": 0.06,
    "injury_penalty": 0.07,
}

# Sigmoid steepness — controls how sharply win prob changes with score diff
SIGMOID_SCALE = 8.0

# League average baselines for normalization (approximate 2024-25 values)
LEAGUE_BASELINES = {
    "net_rating": {"mean": 0.0, "std": 5.5},
    "def_rating": {"mean": 113.0, "std": 4.0},
    "efg_pct": {"mean": 0.527, "std": 0.018},
    "tov_pct": {"mean": 13.5, "std": 1.5},
    "oreb_pct": {"mean": 0.27, "std": 0.04},
}


def _z_score(value: float, key: str) -> float:
    """Normalize a stat to a z-score clamped to [-2, 2]."""
    baseline = LEAGUE_BASELINES.get(key)
    if not baseline or baseline["std"] == 0:
        return 0.0
    z = (value - baseline["mean"]) / baseline["std"]
    return max(-2.0, min(2.0, z))


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


@dataclass
class StatisticalResult:
    home_win_prob: float
    home_score: float
    away_score: float
    stat_contributions: dict[str, dict]  # per-stat breakdown for UI display


def compute_team_score(stats: NBATeamAdvancedStats, is_home: bool) -> tuple[float, dict]:
    """
    Compute the statistical score for one team.
    Returns (score, per_stat_contributions) for explainability.
    """
    contributions: dict[str, float] = {}

    # Net rating (higher = better)
    z_net = _z_score(stats.net_rating, "net_rating")
    contributions["net_rating"] = (z_net + 2) / 4 * STAT_WEIGHTS["net_rating"]

    # Defensive rating (lower = better — invert)
    z_def = _z_score(stats.def_rating, "def_rating")
    contributions["def_rating"] = ((-z_def) + 2) / 4 * STAT_WEIGHTS["def_rating"]

    # eFG% (higher = better)
    z_efg = _z_score(stats.efg_pct, "efg_pct")
    contributions["efg_pct"] = (z_efg + 2) / 4 * STAT_WEIGHTS["efg_pct"]

    # TOV% (lower = better — invert)
    z_tov = _z_score(stats.tov_pct, "tov_pct")
    contributions["tov_pct"] = ((-z_tov) + 2) / 4 * STAT_WEIGHTS["tov_pct"]

    # OREB% (higher = better)
    z_oreb = _z_score(stats.oreb_pct, "oreb_pct")
    contributions["oreb_pct"] = (z_oreb + 2) / 4 * STAT_WEIGHTS["oreb_pct"]

    # Recent form (last 10)
    total_g = stats.last10_wins + stats.last10_losses
    form_pct = stats.last10_wins / total_g if total_g > 0 else 0.5
    contributions["last10_form"] = form_pct * STAT_WEIGHTS["last10_form"]

    # Home/away split
    split_net = stats.home_net_rating if is_home else stats.away_net_rating
    z_split = _z_score(split_net, "net_rating")
    contributions["home_away_split"] = (z_split + 2) / 4 * STAT_WEIGHTS["home_away_split"]

    # Injury penalty (already negative in impact_score)
    # injury_impact_score is e.g. -9.5; convert to a 0-1 penalty
    injury_penalty = max(-1.0, stats.injury_impact_score / 15.0)  # normalize to [-1, 0]
    contributions["injury_penalty"] = injury_penalty * STAT_WEIGHTS["injury_penalty"]

    total_score = sum(contributions.values())
    return total_score, contributions


def predict_statistical(
    home: NBATeamAdvancedStats,
    away: NBATeamAdvancedStats,
) -> StatisticalResult:
    """
    Run the statistical prediction for a home vs. away matchup.
    """
    home_score, home_contributions = compute_team_score(home, is_home=True)
    away_score, away_contributions = compute_team_score(away, is_home=False)

    # Convert score differential to probability via sigmoid
    diff = home_score - away_score
    home_win_prob = _sigmoid(SIGMOID_SCALE * diff)

    # Build per-stat breakdown for explainability
    stat_contributions: dict[str, dict] = {}
    all_keys = set(home_contributions) | set(away_contributions)
    for key in all_keys:
        home_c = home_contributions.get(key, 0.0)
        away_c = away_contributions.get(key, 0.0)
        stat_contributions[key] = {
            "home": home_c,
            "away": away_c,
            "favors": "home" if home_c > away_c else ("away" if away_c > home_c else "neutral"),
            "weight": STAT_WEIGHTS.get(key, 0.0),
        }

    return StatisticalResult(
        home_win_prob=home_win_prob,
        home_score=home_score,
        away_score=away_score,
        stat_contributions=stat_contributions,
    )
