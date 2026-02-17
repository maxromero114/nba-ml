"""
Data pipeline orchestrator.

Coordinates: schedule fetch → team stats fetch → injury report → predictions → cache.
Called at startup and on manual refresh.
"""

import asyncio
import logging
from datetime import datetime, timezone

from backend.data.cache import get_cache, CACHE_TTLS
from backend.data.fetchers.balldontlie import fetch_games_today
from backend.data.fetchers.injuries import fetch_injury_report, compute_team_injury_impact
from backend.data.fetchers.nba_stats import build_all_team_stats
from backend.data.schemas import BDLGame, NBATeamAdvancedStats, InjuredPlayer
from backend.models.hybrid import predict_hybrid
from backend.schemas.api import (
    GamePredictionOut,
    InjuredPlayerOut,
    KeyFactorOut,
    StatComparisonOut,
    TeamSideOut,
)

logger = logging.getLogger(__name__)

# Pipeline state
_pipeline_status: str = "idle"
_pipeline_last_run: str | None = None
_pipeline_game_count: int = 0
_pipeline_message: str = "Not yet run"


def get_pipeline_status() -> dict:
    return {
        "status": _pipeline_status,
        "last_updated": _pipeline_last_run,
        "game_count": _pipeline_game_count,
        "message": _pipeline_message,
    }


def _format_time(game: BDLGame) -> str:
    """Format the tip-off time for display."""
    t = game.time or "TBD"
    # balldontlie returns time like "7:30 pm" or "TBD"
    if t and t != "TBD":
        # Normalize to "7:30 PM ET" format
        t = t.strip().upper()
        if "ET" not in t:
            t += " ET"
    return t


def _team_side_out(
    stats: NBATeamAdvancedStats,
    win_prob: float,
    statistical_prob: float,
    ml_prob: float,
    injuries: list[InjuredPlayer],
) -> TeamSideOut:
    injured_out = [
        InjuredPlayerOut(
            player_name=p.player_name,
            status=p.status,
            reason=p.reason,
            is_starter=p.is_starter,
        )
        for p in injuries
        if p.status in ("Out", "Doubtful", "Questionable")
    ]

    return TeamSideOut(
        team_id=stats.team_id,
        team_name=stats.team_name,
        abbreviation=stats.abbreviation,
        win_probability=win_prob,
        statistical_score=statistical_prob,
        ml_score=ml_prob,
        off_rating=stats.off_rating,
        def_rating=stats.def_rating,
        net_rating=stats.net_rating,
        efg_pct=stats.efg_pct,
        tov_pct=stats.tov_pct,
        oreb_pct=stats.oreb_pct,
        pace=stats.pace,
        last10_wins=stats.last10_wins,
        last10_losses=stats.last10_losses,
        win_pct=stats.win_pct,
        injured_players=injured_out,
        injury_impact_score=stats.injury_impact_score,
    )


async def run_pipeline() -> dict:
    """
    Full pipeline: fetch data → predict → cache.
    Returns pipeline status dict.
    """
    global _pipeline_status, _pipeline_last_run, _pipeline_game_count, _pipeline_message

    _pipeline_status = "running"
    _pipeline_message = "Pipeline started"
    logger.info("Pipeline started")

    try:
        # Step 1: Today's schedule
        games = await fetch_games_today()
        if not games:
            _pipeline_status = "no_games_today"
            _pipeline_game_count = 0
            _pipeline_message = "No NBA games scheduled today"
            _pipeline_last_run = datetime.now(timezone.utc).isoformat()
            # Cache empty result
            get_cache().set("predictions_today", [], ttl=CACHE_TTLS["schedule_today"])
            logger.info("No games today")
            return get_pipeline_status()

        logger.info(f"Found {len(games)} game(s) today")

        # Step 2: Team stats (all 30 teams in one set of calls)
        all_stats = await build_all_team_stats()

        # Step 3: Injury report
        injury_report = await fetch_injury_report()

        # Step 4: Apply injuries to team stats
        for abbr, stats in all_stats.items():
            team_injuries = injury_report.get(abbr, [])
            if team_injuries:
                impact, notable_names = compute_team_injury_impact(team_injuries)
                stats.injury_impact_score = impact
                stats.injured_starters = notable_names

        # Step 5: Generate predictions for each game
        predictions: list[GamePredictionOut] = []
        now_str = datetime.now(timezone.utc).isoformat()

        for game in games:
            home_abbr = game.home_team.abbreviation
            away_abbr = game.visitor_team.abbreviation

            home_stats = all_stats.get(home_abbr)
            away_stats = all_stats.get(away_abbr)

            if not home_stats or not away_stats:
                logger.warning(
                    f"Missing stats for {home_abbr} or {away_abbr} — skipping game {game.id}"
                )
                continue

            # Run hybrid prediction
            pred = predict_hybrid(home_stats, away_stats)

            home_injuries = injury_report.get(home_abbr, [])
            away_injuries = injury_report.get(away_abbr, [])

            # Build output object
            game_out = GamePredictionOut(
                game_id=game.id,
                game_date=game.date,
                tip_off_time=_format_time(game),
                home=_team_side_out(
                    home_stats,
                    win_prob=pred.home_win_prob,
                    statistical_prob=pred.statistical_home_prob,
                    ml_prob=pred.ml_home_prob,
                    injuries=home_injuries,
                ),
                away=_team_side_out(
                    away_stats,
                    win_prob=1 - pred.home_win_prob,
                    statistical_prob=1 - pred.statistical_home_prob,
                    ml_prob=1 - pred.ml_home_prob,
                    injuries=away_injuries,
                ),
                predicted_winner=pred.predicted_winner,
                confidence=pred.confidence,
                confidence_label=pred.confidence_label,
                headline=pred.headline,
                narrative=pred.narrative,
                defensive_matchup=pred.defensive_matchup,
                pace_narrative=pred.pace_narrative,
                key_factors=[
                    KeyFactorOut(
                        factor=f.factor,
                        detail=f.detail,
                        favors=f.favors,
                        impact=f.impact,
                    )
                    for f in pred.key_factors
                ],
                stat_comparisons=[
                    StatComparisonOut(
                        stat_name=c.stat_name,
                        stat_key=c.stat_key,
                        home_value=c.home_value,
                        away_value=c.away_value,
                        home_better=c.home_better,
                        difference=c.difference,
                        weight=c.weight,
                        description=c.description,
                        home_formatted=c.home_formatted,
                        away_formatted=c.away_formatted,
                    )
                    for c in pred.stat_comparisons
                ],
                model_agreement=pred.model_agreement,
                statistical_home_prob=pred.statistical_home_prob,
                ml_home_prob=pred.ml_home_prob,
                prediction_generated_at=now_str,
            )
            predictions.append(game_out)

        # Step 6: Cache
        predictions_dicts = [p.model_dump() for p in predictions]
        get_cache().set("predictions_today", predictions_dicts, ttl=CACHE_TTLS["predictions"])
        get_cache().set("pipeline_last_run", now_str, ttl=86400)

        _pipeline_status = "ok"
        _pipeline_game_count = len(predictions)
        _pipeline_last_run = now_str
        _pipeline_message = f"Successfully predicted {len(predictions)} game(s)"
        logger.info(f"Pipeline complete: {len(predictions)} predictions cached")

    except Exception as exc:
        _pipeline_status = "error"
        _pipeline_message = str(exc)
        _pipeline_last_run = datetime.now(timezone.utc).isoformat()
        logger.exception(f"Pipeline failed: {exc}")

    return get_pipeline_status()
