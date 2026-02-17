from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class KeyFactorOut(BaseModel):
    factor: str
    detail: str
    favors: str   # "home" | "away" | "neutral"
    impact: str   # "high" | "medium" | "low"


class StatComparisonOut(BaseModel):
    stat_name: str
    stat_key: str
    home_value: float
    away_value: float
    home_better: bool
    difference: float
    weight: float
    description: str
    home_formatted: str
    away_formatted: str


class InjuredPlayerOut(BaseModel):
    player_name: str
    status: str
    reason: str
    is_starter: bool


class TeamSideOut(BaseModel):
    team_id: int
    team_name: str
    abbreviation: str
    win_probability: float
    statistical_score: float
    ml_score: float
    # Current season stats for display
    off_rating: float
    def_rating: float
    net_rating: float
    efg_pct: float
    tov_pct: float
    oreb_pct: float
    pace: float
    last10_wins: int
    last10_losses: int
    win_pct: float
    # Injuries
    injured_players: list[InjuredPlayerOut] = []
    injury_impact_score: float


class GamePredictionOut(BaseModel):
    game_id: int
    game_date: str
    tip_off_time: str
    home: TeamSideOut
    away: TeamSideOut
    predicted_winner: str          # "home" | "away"
    confidence: float
    confidence_label: str          # "Lean" | "Likely" | "Strong" | "Lock"
    headline: str
    narrative: str
    defensive_matchup: str
    pace_narrative: str
    key_factors: list[KeyFactorOut]
    stat_comparisons: list[StatComparisonOut]
    model_agreement: bool
    statistical_home_prob: float
    ml_home_prob: float
    prediction_generated_at: str


class PipelineStatusOut(BaseModel):
    status: str                    # "ok" | "stale" | "error" | "no_games_today" | "running"
    last_updated: Optional[str]
    game_count: int
    message: str


class ModelInfoOut(BaseModel):
    model_type: str
    trained_at: Optional[str]
    accuracy: float
    feature_count: int
    feature_importances: dict[str, float]
    loaded: bool


class HealthOut(BaseModel):
    status: str
    version: str


class ReadinessOut(BaseModel):
    cache_warm: bool
    model_loaded: bool
    ready: bool
