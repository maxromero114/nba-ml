from pydantic import BaseModel, Field
from typing import Optional


class NBATeamAdvancedStats(BaseModel):
    team_id: int
    team_name: str
    abbreviation: str
    season: str

    # Offensive
    off_rating: float = 0.0        # Points per 100 possessions on offense
    efg_pct: float = 0.0           # Effective field goal %
    ts_pct: float = 0.0            # True shooting %
    tov_pct: float = 0.0           # Turnover % (lower = better)
    oreb_pct: float = 0.0          # Offensive rebound %
    ft_rate: float = 0.0           # FTA / FGA

    # Defensive
    def_rating: float = 0.0        # Points allowed per 100 possessions (lower = better)
    opp_efg_pct: float = 0.0       # Opponent eFG% allowed
    opp_tov_pct: float = 0.0       # Turnovers forced rate
    dreb_pct: float = 0.0          # Defensive rebound %
    opp_ft_rate: float = 0.0       # Opponent FT rate allowed

    # Pace & overall
    pace: float = 0.0              # Possessions per 48 min
    net_rating: float = 0.0        # off_rating - def_rating
    win_pct: float = 0.0           # Season win %

    # Recent form (last 10 games)
    last10_wins: int = 0
    last10_losses: int = 0

    # Home/Away splits
    home_net_rating: float = 0.0
    away_net_rating: float = 0.0
    home_off_rating: float = 0.0
    home_def_rating: float = 0.0
    away_off_rating: float = 0.0
    away_def_rating: float = 0.0

    # Injury impact (populated by injury fetcher)
    injured_starters: list[str] = Field(default_factory=list)
    injury_impact_score: float = 0.0  # 0.0 = no impact, negative = hurts team


class BDLTeam(BaseModel):
    id: int
    abbreviation: str
    city: str
    conference: str
    division: str
    full_name: str
    name: str


class BDLGame(BaseModel):
    id: int
    date: str                          # "YYYY-MM-DD"
    status: str                        # "Final" | "scheduled" | in-progress string
    time: Optional[str] = None         # "7:30 PM ET"
    home_team: BDLTeam
    visitor_team: BDLTeam
    home_team_score: Optional[int] = None
    visitor_team_score: Optional[int] = None


class InjuredPlayer(BaseModel):
    player_name: str
    team_abbreviation: str
    status: str                        # "Out" | "Doubtful" | "Questionable"
    reason: str = ""
    is_starter: bool = False
    impact_score: float = 0.0         # Estimated ppg impact (negative)
