"""
Layer 3: Hybrid prediction combiner.

Blends the statistical model (45%) with the ML model (55%) to produce the final
win probability, confidence label, key factors, and narrative text.
"""

import logging
import random
from dataclasses import dataclass, field

from backend.data.schemas import NBATeamAdvancedStats
from backend.models import ml_model, statistical
from backend.models.features import build_feature_vector

logger = logging.getLogger(__name__)

# Blend weights
STATISTICAL_WEIGHT = 0.45
ML_WEIGHT = 0.55

# Confidence thresholds
CONFIDENCE_LABELS = [
    (0.75, "Lock"),
    (0.65, "Strong"),
    (0.57, "Likely"),
    (0.50, "Lean"),
]

# Readable stat names for UI display
STAT_DISPLAY_NAMES: dict[str, str] = {
    "net_rating": "Net Rating",
    "def_rating": "Defensive Rating",
    "efg_pct": "Eff. Field Goal %",
    "tov_pct": "Turnover Rate",
    "oreb_pct": "Off. Rebound %",
    "last10_form": "Recent Form (L10)",
    "home_away_split": "Home/Away Split",
    "injury_penalty": "Injury Impact",
}

STAT_DESCRIPTIONS: dict[str, str] = {
    "net_rating": "Points scored minus allowed per 100 possessions",
    "def_rating": "Points allowed per 100 possessions (lower = better)",
    "efg_pct": "FG% adjusted for the extra value of 3-pointers",
    "tov_pct": "How often a team gives the ball away (lower = better)",
    "oreb_pct": "Percentage of offensive rebounds grabbed",
    "last10_form": "Win rate over the last 10 games",
    "home_away_split": "Net rating at home vs. on the road",
    "injury_penalty": "Expected point impact of injured players",
}


@dataclass
class KeyFactor:
    factor: str
    detail: str
    favors: str   # "home" | "away" | "neutral"
    impact: str   # "high" | "medium" | "low"


@dataclass
class StatComparison:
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


@dataclass
class HybridPrediction:
    home_win_prob: float
    statistical_home_prob: float
    ml_home_prob: float
    predicted_winner: str          # "home" | "away"
    confidence: float              # 0.5 - 1.0
    confidence_label: str
    model_agreement: bool
    headline: str
    narrative: str
    key_factors: list[KeyFactor] = field(default_factory=list)
    stat_comparisons: list[StatComparison] = field(default_factory=list)
    defensive_matchup: str = ""
    pace_narrative: str = ""


def _confidence_label(prob: float) -> str:
    confidence = max(prob, 1 - prob)
    for threshold, label in CONFIDENCE_LABELS:
        if confidence >= threshold:
            return label
    return "Lean"


def _format_stat(key: str, value: float) -> str:
    if key in ("efg_pct", "tov_pct", "oreb_pct", "win_pct"):
        return f"{value:.1%}"
    if key in ("net_rating", "off_rating", "def_rating"):
        return f"{value:.1f}"
    if key == "last10_form":
        return f"{value:.0%}"
    return f"{value:.2f}"


def _build_stat_comparisons(
    home: NBATeamAdvancedStats,
    away: NBATeamAdvancedStats,
    stat_contributions: dict[str, dict],
) -> list[StatComparison]:
    """Build the side-by-side stat comparison list."""

    stat_raw_values = {
        "net_rating": (home.net_rating, away.net_rating, True),   # True = higher is better
        "def_rating": (home.def_rating, away.def_rating, False),  # False = lower is better
        "efg_pct": (home.efg_pct, away.efg_pct, True),
        "tov_pct": (home.tov_pct, away.tov_pct, False),
        "oreb_pct": (home.oreb_pct, away.oreb_pct, True),
        "last10_form": (
            home.last10_wins / max(1, home.last10_wins + home.last10_losses),
            away.last10_wins / max(1, away.last10_wins + away.last10_losses),
            True,
        ),
    }

    comparisons = []
    for key, (home_val, away_val, higher_is_better) in stat_raw_values.items():
        home_better = (home_val > away_val) if higher_is_better else (home_val < away_val)
        diff = abs(home_val - away_val)

        comp = StatComparison(
            stat_name=STAT_DISPLAY_NAMES.get(key, key),
            stat_key=key,
            home_value=home_val,
            away_value=away_val,
            home_better=home_better,
            difference=diff,
            weight=statistical.STAT_WEIGHTS.get(key, 0.0),
            description=STAT_DESCRIPTIONS.get(key, ""),
            home_formatted=_format_stat(key, home_val),
            away_formatted=_format_stat(key, away_val),
        )
        comparisons.append(comp)

    # Sort by weight descending
    comparisons.sort(key=lambda c: c.weight, reverse=True)
    return comparisons


def _extract_key_factors(
    home: NBATeamAdvancedStats,
    away: NBATeamAdvancedStats,
    winner: str,
    stat_comparisons: list[StatComparison],
) -> list[KeyFactor]:
    """Extract the top 3 factors that most strongly favor the predicted winner."""
    winner_home = winner == "home"
    factors = []

    for comp in stat_comparisons:
        if len(factors) >= 3:
            break
        favors_winner = comp.home_better == winner_home

        if not favors_winner:
            continue

        # Map to human-readable key factors
        if comp.stat_key == "net_rating":
            detail = (
                f"{home.team_name if winner_home else away.team_name} "
                f"outscores opponents by {abs(home.net_rating - away.net_rating):.1f} pts/100 more"
            )
            impact = "high"
        elif comp.stat_key == "def_rating":
            winner_def = home.def_rating if winner_home else away.def_rating
            detail = (
                f"{home.team_name if winner_home else away.team_name} "
                f"allows {winner_def:.1f} pts/100 — "
                f"top {_approx_rank(winner_def, 'def_rating')} defense"
            )
            impact = "high"
        elif comp.stat_key == "efg_pct":
            winner_efg = home.efg_pct if winner_home else away.efg_pct
            loser_efg = away.efg_pct if winner_home else home.efg_pct
            detail = f"Shoots {winner_efg:.1%} eFG% vs. opponent's {loser_efg:.1%}"
            impact = "medium"
        elif comp.stat_key == "tov_pct":
            winner_tov = home.tov_pct if winner_home else away.tov_pct
            detail = f"Turns it over only {winner_tov:.1f}% of possessions (league elite)"
            impact = "medium"
        elif comp.stat_key == "oreb_pct":
            winner_oreb = home.oreb_pct if winner_home else away.oreb_pct
            detail = f"Crashes the glass at {winner_oreb:.1%} OREB rate — second chances matter"
            impact = "low"
        elif comp.stat_key == "last10_form":
            winner_w = home.last10_wins if winner_home else away.last10_wins
            winner_l = home.last10_losses if winner_home else away.last10_losses
            detail = f"{winner_w}-{winner_l} in their last 10 — hot right now"
            impact = "medium"
        else:
            detail = f"{comp.stat_name}: advantage to {'home' if winner_home else 'away'} team"
            impact = "low"

        factors.append(KeyFactor(
            factor=comp.stat_name,
            detail=detail,
            favors=winner,
            impact=impact,
        ))

    # Add injury factor if significant
    if home.injury_impact_score < -3.0 and not winner_home:
        factors.append(KeyFactor(
            factor="Injury Report",
            detail=f"{home.team_name} missing key players: {', '.join(home.injured_starters[:2])}",
            favors="away",
            impact="high",
        ))
    elif away.injury_impact_score < -3.0 and winner_home:
        factors.append(KeyFactor(
            factor="Injury Report",
            detail=f"{away.team_name} missing key players: {', '.join(away.injured_starters[:2])}",
            favors="home",
            impact="high",
        ))

    return factors[:3]


def _approx_rank(value: float, stat: str) -> str:
    """Rough approximation of league rank for narrative text."""
    if stat == "def_rating":
        if value < 109:
            return "1-5"
        if value < 111:
            return "5-10"
        if value < 113:
            return "10-15"
        return "15+"
    return "top"


HEADLINE_TEMPLATES = {
    "def_dominant": [
        "Defense locks this one up",
        "A defensive slugfest incoming",
        "Stop first, ask questions later",
        "The trenches decide this one",
    ],
    "shooting_edge": [
        "Better shooting wins games — simple",
        "Buckets decide this one",
        "The shot-makers have the edge",
        "This is an eFG% game",
    ],
    "pace_mismatch": [
        "One team wants to run, the other doesn't",
        "The tempo battle is the real matchup",
        "Pace control = possession control",
    ],
    "hot_team": [
        "Form is everything right now",
        "Don't bet against the hot hand",
        "Momentum is real in the NBA",
        "They're on fire — don't sleep on form",
    ],
    "injury_news": [
        "The injury report changes everything",
        "Missing key pieces tonight",
        "Roster health is the story here",
    ],
    "close_game": [
        "Too close to call — buckle up",
        "This one could go either way",
        "Models are split on this one",
        "Coin flip territory",
    ],
}


def _generate_headline(
    home: NBATeamAdvancedStats,
    away: NBATeamAdvancedStats,
    winner: str,
    confidence: float,
    key_factors: list[KeyFactor],
) -> str:
    if confidence < 0.55:
        return random.choice(HEADLINE_TEMPLATES["close_game"])

    primary_factor = key_factors[0].factor if key_factors else ""

    if "Injury" in primary_factor:
        return random.choice(HEADLINE_TEMPLATES["injury_news"])
    if "Defensive" in primary_factor or "Defense" in primary_factor:
        return random.choice(HEADLINE_TEMPLATES["def_dominant"])
    if "Form" in primary_factor or "Recent" in primary_factor:
        return random.choice(HEADLINE_TEMPLATES["hot_team"])
    if "Field Goal" in primary_factor or "eFG" in primary_factor:
        return random.choice(HEADLINE_TEMPLATES["shooting_edge"])

    pace_diff = abs(home.pace - away.pace)
    if pace_diff > 3.0:
        return random.choice(HEADLINE_TEMPLATES["pace_mismatch"])

    return random.choice(HEADLINE_TEMPLATES["def_dominant"])


NARRATIVE_TEMPLATES = {
    "home_def_dominant": (
        "{winner} brings the {rank} defense in the league tonight ({def_rating:.1f} DefRtg). "
        "{loser}'s offense is shooting {loser_efg:.1%} eFG% on the season, "
        "and that number typically shrinks against elite defensive schemes. "
        "Expect a lower-scoring, grind-it-out game that favors {winner}."
    ),
    "away_def_dominant": (
        "{winner} travels but brings their defense with them — {def_rating:.1f} DefRtg "
        "is the {rank} mark in the league. {loser} at home won't be able to generate "
        "enough quality looks against that scheme. The road team wins this one on the defensive end."
    ),
    "shooting_home": (
        "{winner} has the shooting edge: {winner_efg:.1%} eFG% vs. {loser}'s {loser_efg:.1%}. "
        "Better shooting is one of the most reliable predictors of game outcomes in the modern NBA. "
        "At home with a shooting advantage, {winner} is well-positioned to pull away."
    ),
    "shooting_away": (
        "{winner} on the road, but the shot quality edge is clear — {winner_efg:.1%} eFG% "
        "against {loser}'s {loser_efg:.1%}. Even on the road, shooting efficiency travels. "
        "The model gives the visitor the edge here."
    ),
    "form_based": (
        "{winner} comes in {last10_w}-{last10_l} in their last 10. "
        "Recent form is a meaningful signal in basketball — teams that are playing well "
        "tend to sustain it. {loser} ({loser_w}-{loser_l} L10) hasn't found the same rhythm. "
        "The hot team gets the nod."
    ),
    "injury_factor": (
        "{loser} is dealing with significant injury news — {injured_names} are listed as out or doubtful. "
        "Losing that kind of production is hard to cover in today's game. "
        "{winner} doesn't need to be great tonight — {loser} just needs to survive short-handed."
    ),
    "close_call": (
        "The models are nearly split on this one — {winner} gets the edge by a slim margin "
        "({prob:.0%} win probability). {winner} holds a slight advantage in net rating "
        "({winner_net:.1f} vs. {loser_net:.1f}). "
        "Don't read too much into this pick."
    ),
}


def _generate_narrative(
    home: NBATeamAdvancedStats,
    away: NBATeamAdvancedStats,
    winner: str,
    home_win_prob: float,
    key_factors: list[KeyFactor],
) -> str:
    winner_stats = home if winner == "home" else away
    loser_stats = away if winner == "home" else home
    winner_name = winner_stats.team_name
    loser_name = loser_stats.team_name
    confidence = max(home_win_prob, 1 - home_win_prob)

    # Check injury factor
    injured_names = winner_stats.injured_starters if winner == "away" else loser_stats.injured_starters
    significant_injuries = loser_stats.injury_impact_score < -4.0

    if significant_injuries and injured_names:
        template = NARRATIVE_TEMPLATES["injury_factor"]
        return template.format(
            winner=winner_name,
            loser=loser_name,
            injured_names=", ".join(injured_names[:2]),
        )

    if confidence < 0.55:
        prob = home_win_prob if winner == "home" else 1 - home_win_prob
        return NARRATIVE_TEMPLATES["close_call"].format(
            winner=winner_name,
            loser=loser_name,
            prob=prob,
            winner_net=winner_stats.net_rating,
            loser_net=loser_stats.net_rating,
        )

    primary = key_factors[0].factor if key_factors else ""

    if "Defensive" in primary or "Defense" in primary or "Rating" in primary:
        template_key = "home_def_dominant" if winner == "home" else "away_def_dominant"
        return NARRATIVE_TEMPLATES[template_key].format(
            winner=winner_name,
            loser=loser_name,
            def_rating=winner_stats.def_rating,
            loser_efg=loser_stats.efg_pct,
            rank=_approx_rank(winner_stats.def_rating, "def_rating"),
        )

    if "Form" in primary or "Recent" in primary:
        return NARRATIVE_TEMPLATES["form_based"].format(
            winner=winner_name,
            loser=loser_name,
            last10_w=winner_stats.last10_wins,
            last10_l=winner_stats.last10_losses,
            loser_w=loser_stats.last10_wins,
            loser_l=loser_stats.last10_losses,
        )

    template_key = "shooting_home" if winner == "home" else "shooting_away"
    return NARRATIVE_TEMPLATES[template_key].format(
        winner=winner_name,
        loser=loser_name,
        winner_efg=winner_stats.efg_pct,
        loser_efg=loser_stats.efg_pct,
    )


def _generate_defensive_matchup(
    home: NBATeamAdvancedStats,
    away: NBATeamAdvancedStats,
) -> str:
    """Generate a defensive matchup narrative."""
    def_edge = "home" if home.def_rating < away.def_rating else "away"
    better_def = home if def_edge == "home" else away
    worse_off = away if def_edge == "home" else home

    return (
        f"{better_def.team_name}'s defense ({better_def.def_rating:.1f} DefRtg) "
        f"matches up against {worse_off.team_name}'s offense "
        f"({worse_off.off_rating:.1f} OffRtg). "
        f"The defensive edge belongs to {better_def.team_name}, "
        f"who also limits opponents to {better_def.opp_efg_pct:.1%} eFG% — "
        f"a key indicator of defensive scheme effectiveness."
    )


def _generate_pace_narrative(
    home: NBATeamAdvancedStats,
    away: NBATeamAdvancedStats,
) -> str:
    """Generate a pace/tempo narrative."""
    pace_diff = abs(home.pace - away.pace)
    faster = home if home.pace > away.pace else away
    slower = away if home.pace > away.pace else home

    if pace_diff < 1.5:
        return (
            f"Both teams run at similar paces ({home.pace:.1f} vs. {away.pace:.1f} poss/48), "
            f"so neither side gains a significant tempo advantage tonight."
        )

    return (
        f"{faster.team_name} wants to push the pace ({faster.pace:.1f} poss/48), "
        f"while {slower.team_name} prefers a slower game ({slower.pace:.1f}). "
        f"{'Home court gives ' + faster.team_name + ' the tempo advantage.' if faster.team_name == home.team_name else slower.team_name + ' will try to use home court to impose their preferred pace.'}"
    )


def predict_hybrid(
    home: NBATeamAdvancedStats,
    away: NBATeamAdvancedStats,
) -> HybridPrediction:
    """
    Run the full hybrid prediction for a game.
    """
    # Layer 1: Statistical
    stat_result = statistical.predict_statistical(home, away)

    # Layer 2: ML
    features = build_feature_vector(home, away)
    ml_home_prob = ml_model.predict_proba(features)

    # Layer 3: Blend
    if ml_model.is_loaded():
        final_home_prob = (
            stat_result.home_win_prob * STATISTICAL_WEIGHT
            + ml_home_prob * ML_WEIGHT
        )
    else:
        # Fallback to statistical only
        final_home_prob = stat_result.home_win_prob

    # Determine winner and confidence
    predicted_winner = "home" if final_home_prob >= 0.5 else "away"
    confidence = max(final_home_prob, 1 - final_home_prob)
    conf_label = _confidence_label(final_home_prob)

    # Model agreement
    stat_winner = "home" if stat_result.home_win_prob >= 0.5 else "away"
    ml_winner = "home" if ml_home_prob >= 0.5 else "away"
    model_agreement = stat_winner == ml_winner

    # Build comparisons and factors
    stat_comparisons = _build_stat_comparisons(home, away, stat_result.stat_contributions)
    key_factors = _extract_key_factors(home, away, predicted_winner, stat_comparisons)

    headline = _generate_headline(home, away, predicted_winner, confidence, key_factors)
    narrative = _generate_narrative(home, away, predicted_winner, final_home_prob, key_factors)
    defensive_matchup = _generate_defensive_matchup(home, away)
    pace_narrative = _generate_pace_narrative(home, away)

    return HybridPrediction(
        home_win_prob=final_home_prob,
        statistical_home_prob=stat_result.home_win_prob,
        ml_home_prob=ml_home_prob,
        predicted_winner=predicted_winner,
        confidence=confidence,
        confidence_label=conf_label,
        model_agreement=model_agreement,
        headline=headline,
        narrative=narrative,
        key_factors=key_factors,
        stat_comparisons=stat_comparisons,
        defensive_matchup=defensive_matchup,
        pace_narrative=pace_narrative,
    )
