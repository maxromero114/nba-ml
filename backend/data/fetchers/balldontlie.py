"""
balldontlie.io fetcher for NBA schedules and game data.
Free tier: 60 req/min. Register at balldontlie.io for a free API key.
"""

import logging
from datetime import date, datetime, timezone

from backend.config import settings
from backend.data.cache import get_cache, CACHE_TTLS
from backend.data.fetchers.base import fetch_json
from backend.data.schemas import BDLGame, BDLTeam

logger = logging.getLogger(__name__)

BASE_URL = "https://api.balldontlie.io/v1"


def _get_headers() -> dict[str, str]:
    headers = {}
    if settings.balldontlie_api_key:
        headers["Authorization"] = settings.balldontlie_api_key
    return headers


def _parse_game(raw: dict) -> BDLGame:
    home_raw = raw["home_team"]
    away_raw = raw["visitor_team"]

    home_team = BDLTeam(
        id=home_raw["id"],
        abbreviation=home_raw["abbreviation"],
        city=home_raw["city"],
        conference=home_raw["conference"],
        division=home_raw["division"],
        full_name=home_raw["full_name"],
        name=home_raw["name"],
    )
    visitor_team = BDLTeam(
        id=away_raw["id"],
        abbreviation=away_raw["abbreviation"],
        city=away_raw["city"],
        conference=away_raw["conference"],
        division=away_raw["division"],
        full_name=away_raw["full_name"],
        name=away_raw["name"],
    )

    return BDLGame(
        id=raw["id"],
        date=raw["date"][:10],  # strip time component
        status=raw.get("status", "scheduled"),
        time=raw.get("time", "TBD"),
        home_team=home_team,
        visitor_team=visitor_team,
        home_team_score=raw.get("home_team_score"),
        visitor_team_score=raw.get("visitor_team_score"),
    )


async def fetch_games_today() -> list[BDLGame]:
    """
    Fetch all NBA games scheduled for today.
    Returns an empty list if there are no games.
    """
    today = date.today().isoformat()
    cache_key = f"schedule_{today}"
    cached = get_cache().get(cache_key)
    if cached is not None:
        return cached

    logger.info(f"Fetching today's NBA schedule ({today}) from balldontlie.io")

    params: dict = {
        "dates[]": today,
        "per_page": 30,
    }

    try:
        data = await fetch_json(
            f"{BASE_URL}/games",
            params=params,
            headers=_get_headers(),
        )
    except Exception as exc:
        logger.error(f"Failed to fetch today's schedule: {exc}")
        return []

    games = [_parse_game(g) for g in data.get("data", [])]
    # Only return games that haven't finished yet, or have no score (pre-game)
    upcoming = [g for g in games if "final" not in g.status.lower()]
    if not upcoming:
        # Fall back to all games if all are final (rare edge case)
        upcoming = games

    get_cache().set(cache_key, upcoming, ttl=CACHE_TTLS["schedule_today"])
    logger.info(f"Found {len(upcoming)} game(s) today")
    return upcoming


async def fetch_games_for_date(game_date: str) -> list[BDLGame]:
    """
    Fetch all games for a specific date (YYYY-MM-DD).
    Used by seed_historical.py.
    """
    cache_key = f"schedule_{game_date}"
    cached = get_cache().get(cache_key)
    if cached is not None:
        return cached

    params: dict = {
        "dates[]": game_date,
        "per_page": 30,
    }

    try:
        data = await fetch_json(
            f"{BASE_URL}/games",
            params=params,
            headers=_get_headers(),
        )
    except Exception as exc:
        logger.error(f"Failed to fetch schedule for {game_date}: {exc}")
        return []

    games = [_parse_game(g) for g in data.get("data", [])]
    get_cache().set(cache_key, games, ttl=CACHE_TTLS["historical_games"])
    return games


async def fetch_games_for_season(season: int, page: int = 1) -> tuple[list[BDLGame], dict]:
    """
    Fetch a page of games for a given season year (e.g. 2023 = 2023-24 season).
    Returns (games, meta) where meta contains pagination info.
    Used by seed_historical.py.
    """
    params: dict = {
        "seasons[]": season,
        "per_page": 100,
        "page": page,
    }

    try:
        data = await fetch_json(
            f"{BASE_URL}/games",
            params=params,
            headers=_get_headers(),
        )
    except Exception as exc:
        logger.error(f"Failed to fetch games for season {season} page {page}: {exc}")
        return [], {}

    games = [_parse_game(g) for g in data.get("data", [])]
    meta = data.get("meta", {})
    return games, meta
