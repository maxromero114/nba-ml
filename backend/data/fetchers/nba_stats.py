"""
stats.nba.com fetcher.

CRITICAL: This API requires specific headers and a 2-second delay between calls.
Missing headers → silent empty data (not an error). Too many fast requests → soft IP block.
"""

import asyncio
import logging
from typing import Optional

from backend.config import settings
from backend.data.cache import get_cache, CACHE_TTLS
from backend.data.fetchers.base import fetch_json
from backend.data.schemas import NBATeamAdvancedStats

logger = logging.getLogger(__name__)

# Required headers — without these stats.nba.com returns empty rowSets
NBA_STATS_HEADERS = {
    "Host": "stats.nba.com",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "x-nba-stats-origin": "stats",
    "x-nba-stats-token": "true",
    "Referer": "https://www.nba.com/",
    "Connection": "keep-alive",
    "Origin": "https://www.nba.com",
}

BASE_URL = "https://stats.nba.com/stats"

# Semaphore created lazily inside the event loop to avoid Python 3.10+ issues
_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(1)
    return _semaphore


async def _safe_fetch(url: str, params: dict) -> dict:
    """Rate-limited wrapper for stats.nba.com fetches."""
    async with _get_semaphore():
        await asyncio.sleep(settings.nba_stats_request_delay)
        return await fetch_json(url, params=params, headers=NBA_STATS_HEADERS)


def _extract_result_set(raw: dict, result_set_index: int = 0) -> tuple[list[str], list[list]]:
    """Extract headers and rows from the NBA.com columnar response format."""
    result_set = raw["resultSets"][result_set_index]
    return result_set["headers"], result_set["rowSet"]


def _rows_to_dicts(headers: list[str], rows: list[list]) -> list[dict]:
    return [dict(zip(headers, row)) for row in rows]


async def fetch_league_advanced_stats(
    season: str | None = None,
    location: str = "",  # "" = all, "Home", "Road"
) -> dict[str, dict]:
    """
    Fetch all 30 teams' advanced stats for the season.
    Returns a dict keyed by team abbreviation.
    location: "" for overall, "Home" for home splits, "Road" for road splits.
    """
    season = season or settings.nba_season
    cache_key = f"nba_advanced_{season}_{location or 'all'}"
    cached = get_cache().get(cache_key)
    if cached:
        return cached

    params = {
        "MeasureType": "Advanced",
        "PerMode": "Per100Possessions",
        "PlusMinus": "N",
        "PaceAdjust": "N",
        "Rank": "Y",
        "Season": season,
        "SeasonType": "Regular Season",
        "Outcome": "",
        "Location": location,
        "Month": "0",
        "SeasonSegment": "",
        "DateFrom": "",
        "DateTo": "",
        "OpponentTeamID": "0",
        "VsConference": "",
        "VsDivision": "",
        "TeamID": "0",
        "Conference": "",
        "Division": "",
        "GameSegment": "",
        "Period": "0",
        "ShotClockRange": "",
        "LastNGames": "0",
    }

    logger.info(f"Fetching NBA advanced stats (season={season}, location={location or 'all'})")
    raw = await _safe_fetch(f"{BASE_URL}/leaguedashteamstats", params)
    headers, rows = _extract_result_set(raw)
    records = _rows_to_dicts(headers, rows)

    result = {}
    for r in records:
        abbr = r.get("TEAM_ABBREVIATION", "")
        result[abbr] = r

    ttl = CACHE_TTLS["team_home_split"] if location else CACHE_TTLS["team_advanced_stats"]
    get_cache().set(cache_key, result, ttl=ttl)
    logger.info(f"Cached advanced stats for {len(result)} teams")
    return result


async def fetch_league_last10_stats(season: str | None = None) -> dict[str, dict]:
    """
    Fetch last-10-games stats for all 30 teams.
    Returns a dict keyed by team abbreviation.
    """
    season = season or settings.nba_season
    cache_key = f"nba_last10_{season}"
    cached = get_cache().get(cache_key)
    if cached:
        return cached

    params = {
        "MeasureType": "Base",
        "PerMode": "PerGame",
        "PlusMinus": "N",
        "PaceAdjust": "N",
        "Rank": "N",
        "Season": season,
        "SeasonType": "Regular Season",
        "Outcome": "",
        "Location": "",
        "Month": "0",
        "SeasonSegment": "",
        "DateFrom": "",
        "DateTo": "",
        "OpponentTeamID": "0",
        "VsConference": "",
        "VsDivision": "",
        "TeamID": "0",
        "Conference": "",
        "Division": "",
        "GameSegment": "",
        "Period": "0",
        "ShotClockRange": "",
        "LastNGames": "10",
    }

    logger.info(f"Fetching NBA last-10 stats (season={season})")
    raw = await _safe_fetch(f"{BASE_URL}/leaguedashteamstats", params)
    headers, rows = _extract_result_set(raw)
    records = _rows_to_dicts(headers, rows)

    result = {}
    for r in records:
        abbr = r.get("TEAM_ABBREVIATION", "")
        result[abbr] = r

    get_cache().set(cache_key, result, ttl=CACHE_TTLS["team_last10"])
    return result


async def fetch_league_base_stats(season: str | None = None) -> dict[str, dict]:
    """
    Fetch base stats (for ft_rate, ts_pct, etc.) for all teams.
    """
    season = season or settings.nba_season
    cache_key = f"nba_base_{season}"
    cached = get_cache().get(cache_key)
    if cached:
        return cached

    params = {
        "MeasureType": "Base",
        "PerMode": "Per100Possessions",
        "PlusMinus": "N",
        "PaceAdjust": "N",
        "Rank": "N",
        "Season": season,
        "SeasonType": "Regular Season",
        "Outcome": "",
        "Location": "",
        "Month": "0",
        "SeasonSegment": "",
        "DateFrom": "",
        "DateTo": "",
        "OpponentTeamID": "0",
        "VsConference": "",
        "VsDivision": "",
        "TeamID": "0",
        "Conference": "",
        "Division": "",
        "GameSegment": "",
        "Period": "0",
        "ShotClockRange": "",
        "LastNGames": "0",
    }

    logger.info(f"Fetching NBA base stats (season={season})")
    raw = await _safe_fetch(f"{BASE_URL}/leaguedashteamstats", params)
    headers, rows = _extract_result_set(raw)
    records = _rows_to_dicts(headers, rows)

    result = {}
    for r in records:
        abbr = r.get("TEAM_ABBREVIATION", "")
        result[abbr] = r

    get_cache().set(cache_key, result, ttl=CACHE_TTLS["team_advanced_stats"])
    return result


async def build_all_team_stats(season: str | None = None) -> dict[str, NBATeamAdvancedStats]:
    """
    Master function: fetches all stat types and merges into NBATeamAdvancedStats objects.
    Results are cached individually per team.
    """
    season = season or settings.nba_season
    cache_key = f"all_team_stats_{season}"
    cached = get_cache().get(cache_key)
    if cached:
        return cached

    # Fetch all data concurrently where possible
    # Note: we still serialize the actual HTTP calls via _semaphore + sleep,
    # but we can kick them off together since the semaphore handles ordering.
    advanced_task = asyncio.create_task(fetch_league_advanced_stats(season, location=""))
    home_task = asyncio.create_task(fetch_league_advanced_stats(season, location="Home"))
    away_task = asyncio.create_task(fetch_league_advanced_stats(season, location="Road"))
    last10_task = asyncio.create_task(fetch_league_last10_stats(season))
    base_task = asyncio.create_task(fetch_league_base_stats(season))

    advanced, home_splits, away_splits, last10, base = await asyncio.gather(
        advanced_task, home_task, away_task, last10_task, base_task
    )

    all_stats: dict[str, NBATeamAdvancedStats] = {}

    for abbr, adv in advanced.items():
        home = home_splits.get(abbr, {})
        away = away_splits.get(abbr, {})
        l10 = last10.get(abbr, {})
        bs = base.get(abbr, {})

        # W and L from last10
        last10_w = int(l10.get("W", 0))
        last10_l = int(l10.get("L", 0))

        stats = NBATeamAdvancedStats(
            team_id=int(adv.get("TEAM_ID", 0)),
            team_name=adv.get("TEAM_NAME", ""),
            abbreviation=abbr,
            season=season,
            # Offensive advanced
            off_rating=float(adv.get("OFF_RATING") or 0),
            efg_pct=float(adv.get("EFG_PCT") or 0),
            ts_pct=float(adv.get("TS_PCT") or 0),
            tov_pct=float(adv.get("TM_TOV_PCT") or 0),
            oreb_pct=float(adv.get("OREB_PCT") or 0),
            ft_rate=float(bs.get("FTA_RATE") or 0),
            # Defensive advanced
            def_rating=float(adv.get("DEF_RATING") or 0),
            opp_efg_pct=float(adv.get("OPP_EFG_PCT") or 0),
            opp_tov_pct=float(adv.get("OPP_TOV_PCT") or 0),
            dreb_pct=float(adv.get("DREB_PCT") or 0),
            opp_ft_rate=float(adv.get("OPP_FTA_RATE") or 0),
            # Pace & overall
            pace=float(adv.get("PACE") or 0),
            net_rating=float(adv.get("NET_RATING") or 0),
            win_pct=float(adv.get("W_PCT") or 0),
            # Recent form
            last10_wins=last10_w,
            last10_losses=last10_l,
            # Home/Away splits
            home_net_rating=float(home.get("NET_RATING") or 0),
            away_net_rating=float(away.get("NET_RATING") or 0),
            home_off_rating=float(home.get("OFF_RATING") or 0),
            home_def_rating=float(home.get("DEF_RATING") or 0),
            away_off_rating=float(away.get("OFF_RATING") or 0),
            away_def_rating=float(away.get("DEF_RATING") or 0),
        )
        all_stats[abbr] = stats

    get_cache().set(cache_key, all_stats, ttl=CACHE_TTLS["team_advanced_stats"])
    logger.info(f"Built stats for {len(all_stats)} teams")
    return all_stats
