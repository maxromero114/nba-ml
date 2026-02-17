"""
Feature engineering for the ML model.
Transforms NBATeamAdvancedStats pairs into a fixed-length numpy feature vector.
"""

import numpy as np
from backend.data.schemas import NBATeamAdvancedStats

FEATURE_NAMES = [
    # Home team
    "home_off_rating",
    "home_def_rating",
    "home_net_rating",
    "home_efg_pct",
    "home_tov_pct",
    "home_oreb_pct",
    "home_pace",
    "home_last10_win_pct",
    "home_home_net_rating",
    "home_win_pct",
    # Away team
    "away_off_rating",
    "away_def_rating",
    "away_net_rating",
    "away_efg_pct",
    "away_tov_pct",
    "away_oreb_pct",
    "away_pace",
    "away_last10_win_pct",
    "away_away_net_rating",
    "away_win_pct",
    # Derived / matchup
    "pace_differential",
    "net_rating_differential",
    "def_rating_differential",
    "efg_differential",
    # Injury impact
    "home_injury_impact",
    "away_injury_impact",
    "injury_differential",
]


def build_feature_vector(
    home: NBATeamAdvancedStats,
    away: NBATeamAdvancedStats,
) -> np.ndarray:
    """
    Build the feature vector for a home vs. away matchup.
    Returns a 1D numpy array of length len(FEATURE_NAMES).
    """
    home_last10 = home.last10_wins / 10.0 if (home.last10_wins + home.last10_losses) > 0 else 0.5
    away_last10 = away.last10_wins / 10.0 if (away.last10_wins + away.last10_losses) > 0 else 0.5

    features = [
        # Home team stats
        home.off_rating,
        home.def_rating,
        home.net_rating,
        home.efg_pct,
        home.tov_pct,
        home.oreb_pct,
        home.pace,
        home_last10,
        home.home_net_rating,
        home.win_pct,
        # Away team stats
        away.off_rating,
        away.def_rating,
        away.net_rating,
        away.efg_pct,
        away.tov_pct,
        away.oreb_pct,
        away.pace,
        away_last10,
        away.away_net_rating,
        away.win_pct,
        # Derived
        abs(home.pace - away.pace),                        # pace_differential
        home.net_rating - away.net_rating,                 # net_rating_differential
        away.def_rating - home.def_rating,                 # def_rating_differential (positive = home D is better)
        home.efg_pct - away.efg_pct,                      # efg_differential
        # Injury
        home.injury_impact_score,
        away.injury_impact_score,
        home.injury_impact_score - away.injury_impact_score,  # injury_differential
    ]

    return np.array(features, dtype=np.float64)


def build_feature_vector_from_dicts(home_dict: dict, away_dict: dict) -> np.ndarray:
    """
    Build feature vector from CSV row dicts (used in historical seeding).
    Keys match the columns written by seed_historical.py.
    Maps derived rolling stats onto the same feature positions as live stats.
    """
    def safe(d: dict, key: str, default: float = 0.0) -> float:
        val = d.get(key)
        if val is None:
            return default
        try:
            return float(val)
        except (ValueError, TypeError):
            return default

    # avg_pts ≈ off_rating proxy (scaled: NBA avg ~113 pts/100, game avg ~115 pts)
    # avg_pts_allowed ≈ def_rating proxy
    # net_pts ≈ net_rating proxy

    h_off   = safe(home_dict, "home_avg_pts", 110.0)
    h_def   = safe(home_dict, "home_avg_pts_allowed", 110.0)
    h_net   = safe(home_dict, "home_net_pts", 0.0)
    h_win   = safe(home_dict, "home_win_pct", 0.5)
    h_l10   = safe(home_dict, "home_last10_win_pct", 0.5)
    h_split = safe(home_dict, "home_split_win_pct", 0.5)

    a_off   = safe(away_dict, "away_avg_pts", 110.0)
    a_def   = safe(away_dict, "away_avg_pts_allowed", 110.0)
    a_net   = safe(away_dict, "away_net_pts", 0.0)
    a_win   = safe(away_dict, "away_win_pct", 0.5)
    a_l10   = safe(away_dict, "away_last10_win_pct", 0.5)
    a_split = safe(away_dict, "away_split_win_pct", 0.5)

    features = [
        # Home — maps to same positions as live feature vector
        h_off,          # off_rating
        h_def,          # def_rating
        h_net,          # net_rating
        h_win,          # efg_pct proxy (win% is predictive)
        0.0,            # tov_pct (not available from game scores)
        0.0,            # oreb_pct (not available)
        0.0,            # pace (not available)
        h_l10,          # last10_win_pct
        h_split,        # home_net_rating proxy (home win%)
        h_win,          # win_pct
        # Away
        a_off,
        a_def,
        a_net,
        a_win,
        0.0,
        0.0,
        0.0,
        a_l10,
        a_split,
        a_win,
        # Derived
        0.0,                    # pace_differential (not available)
        h_net - a_net,          # net_rating_differential
        a_def - h_def,          # def_rating_differential
        h_win - a_win,          # win_pct differential (proxy for efg diff)
        0.0,                    # home_injury_impact
        0.0,                    # away_injury_impact
        0.0,                    # injury_differential
    ]

    return np.array(features, dtype=np.float64)
