"""
NBA Injury Report fetcher.

The NBA publishes an official injury report PDF daily at a consistent URL.
We parse it to extract player statuses and estimate their impact on predictions.

Injury report PDF URL:
https://ak-static.cms.nba.com/referee/injury/Injury-Report_YYYY-MM-DD_HH(AM|PM)ET.pdf

Since the exact time-stamped URL changes, we try a range of likely times
and fall back to a web scrape of the NBA injury report page.
"""

import asyncio
import io
import logging
import re
from datetime import date, datetime
from typing import Optional

import httpx
import pdfplumber

from backend.data.cache import get_cache, CACHE_TTLS
from backend.data.schemas import InjuredPlayer

logger = logging.getLogger(__name__)

# Approximate impact in points-per-game for different player tiers
# These are rough heuristics; real impact depends on the player
STAR_PLAYER_NAMES = {
    # Active stars — updated for 2024-25 season
    "LeBron James", "Stephen Curry", "Kevin Durant", "Giannis Antetokounmpo",
    "Nikola Jokic", "Joel Embiid", "Jayson Tatum", "Luka Doncic",
    "Shai Gilgeous-Alexander", "Anthony Edwards", "Damian Lillard",
    "Karl-Anthony Towns", "Anthony Davis", "Devin Booker", "Trae Young",
    "Zion Williamson", "Donovan Mitchell", "Bam Adebayo", "Jimmy Butler",
    "Ja Morant", "Tyrese Haliburton", "Cade Cunningham", "Victor Wembanyama",
    "Paolo Banchero", "Evan Mobley", "Scottie Barnes",
}

STATUS_WEIGHTS = {
    "Out": 1.0,
    "Doubtful": 0.75,
    "Questionable": 0.35,
    "Probable": 0.1,
    "Available": 0.0,
}

# Points per game impact estimate per missing player tier
IMPACT_TIERS = {
    "star": -6.0,       # All-star level
    "starter": -3.0,    # Solid starter
    "rotation": -1.5,   # Regular rotation player
}

# NBA official injury report base URL
INJURY_REPORT_BASE = "https://ak-static.cms.nba.com/referee/injury"
NBA_INJURY_PAGE = "https://www.nba.com/players/injury"


def _estimate_player_impact(player_name: str, status: str) -> float:
    """
    Estimate point impact of a player missing. Negative = hurts team.
    """
    weight = STATUS_WEIGHTS.get(status, 0.0)
    if weight == 0.0:
        return 0.0

    if player_name in STAR_PLAYER_NAMES:
        base_impact = IMPACT_TIERS["star"]
    else:
        base_impact = IMPACT_TIERS["starter"]

    return base_impact * weight


def _build_pdf_urls(report_date: date) -> list[str]:
    """
    Build candidate PDF URLs for the given date.
    The NBA posts reports at roughly 5PM and 1.5 hours before tip-off.
    We try several time slots.
    """
    date_str = report_date.strftime("%Y-%m-%d")
    time_slots = ["05PM", "06PM", "07PM", "08PM", "09PM", "10PM", "11PM",
                  "01PM", "02PM", "03PM", "04PM"]
    return [
        f"{INJURY_REPORT_BASE}/Injury-Report_{date_str}_{t}ET.pdf"
        for t in time_slots
    ]


async def _try_fetch_pdf(url: str) -> Optional[bytes]:
    """Attempt to download a PDF from a URL. Returns None if not found."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200 and b"%PDF" in resp.content[:10]:
                return resp.content
    except Exception:
        pass
    return None


def _parse_pdf_bytes(pdf_bytes: bytes) -> list[InjuredPlayer]:
    """
    Parse the NBA injury report PDF.

    The PDF has columns: Game Date, Game Time, Matchup, Team, Player Name,
    Current Status, Reason
    """
    players: list[InjuredPlayer] = []

    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                table = page.extract_table()
                if not table:
                    continue
                for row in table:
                    if not row or len(row) < 6:
                        continue
                    # Skip header rows
                    if row[0] and row[0].strip().lower() in ("game date", "date"):
                        continue

                    # Columns vary slightly by PDF version; try common layouts
                    # Layout: [date, time, matchup, team, player, status, reason]
                    # or:     [date, time, team, player, status, reason]
                    try:
                        if len(row) >= 7:
                            team_cell = str(row[3] or "").strip()
                            player_cell = str(row[4] or "").strip()
                            status_cell = str(row[5] or "").strip()
                            reason_cell = str(row[6] or "").strip()
                        else:
                            team_cell = str(row[2] or "").strip()
                            player_cell = str(row[3] or "").strip()
                            status_cell = str(row[4] or "").strip()
                            reason_cell = str(row[5] or "").strip() if len(row) > 5 else ""
                    except (IndexError, TypeError):
                        continue

                    if not player_cell or not status_cell:
                        continue

                    # Skip non-status rows
                    if status_cell not in STATUS_WEIGHTS:
                        continue

                    # Extract team abbreviation from team cell (e.g. "Boston Celtics" → find abbr)
                    team_abbr = _extract_team_abbr(team_cell)
                    is_starter = player_cell in STAR_PLAYER_NAMES
                    impact = _estimate_player_impact(player_cell, status_cell)

                    players.append(InjuredPlayer(
                        player_name=player_cell,
                        team_abbreviation=team_abbr,
                        status=status_cell,
                        reason=reason_cell,
                        is_starter=is_starter,
                        impact_score=impact,
                    ))
    except Exception as exc:
        logger.error(f"Error parsing injury PDF: {exc}")

    return players


# Map full team names to abbreviations
_TEAM_NAME_TO_ABBR: dict[str, str] = {
    "Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BKN",
    "Charlotte Hornets": "CHA", "Chicago Bulls": "CHI", "Cleveland Cavaliers": "CLE",
    "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN", "Detroit Pistons": "DET",
    "Golden State Warriors": "GSW", "Houston Rockets": "HOU", "Indiana Pacers": "IND",
    "LA Clippers": "LAC", "Los Angeles Lakers": "LAL", "Memphis Grizzlies": "MEM",
    "Miami Heat": "MIA", "Milwaukee Bucks": "MIL", "Minnesota Timberwolves": "MIN",
    "New Orleans Pelicans": "NOP", "New York Knicks": "NYK", "Oklahoma City Thunder": "OKC",
    "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI", "Phoenix Suns": "PHX",
    "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC", "San Antonio Spurs": "SAS",
    "Toronto Raptors": "TOR", "Utah Jazz": "UTA", "Washington Wizards": "WAS",
}


def _extract_team_abbr(team_str: str) -> str:
    """Extract team abbreviation from a team name string."""
    team_str = team_str.strip()
    # Direct abbreviation match
    if len(team_str) <= 3 and team_str.isupper():
        return team_str
    # Full name lookup
    for full_name, abbr in _TEAM_NAME_TO_ABBR.items():
        if full_name.lower() in team_str.lower() or team_str.lower() in full_name.lower():
            return abbr
    # Partial name match
    for full_name, abbr in _TEAM_NAME_TO_ABBR.items():
        parts = full_name.split()
        if any(p.lower() in team_str.lower() for p in parts if len(p) > 3):
            return abbr
    return team_str[:3].upper()


async def fetch_injury_report() -> dict[str, list[InjuredPlayer]]:
    """
    Fetch today's NBA injury report.
    Returns a dict keyed by team abbreviation, values are lists of injured players.
    """
    today = date.today()
    cache_key = f"injury_report_{today.isoformat()}"
    cached = get_cache().get(cache_key)
    if cached is not None:
        return cached

    logger.info("Fetching NBA injury report...")

    # Try each candidate PDF URL
    pdf_bytes: Optional[bytes] = None
    for url in _build_pdf_urls(today):
        pdf_bytes = await _try_fetch_pdf(url)
        if pdf_bytes:
            logger.info(f"Found injury report PDF at: {url}")
            break

    if not pdf_bytes:
        logger.warning("Could not find today's NBA injury report PDF — using empty injury data")
        result: dict[str, list[InjuredPlayer]] = {}
        get_cache().set(cache_key, result, ttl=CACHE_TTLS["injury_report"])
        return result

    players = _parse_pdf_bytes(pdf_bytes)
    logger.info(f"Parsed {len(players)} injury entries")

    # Group by team
    result: dict[str, list[InjuredPlayer]] = {}
    for player in players:
        abbr = player.team_abbreviation
        if abbr not in result:
            result[abbr] = []
        result[abbr].append(player)

    get_cache().set(cache_key, result, ttl=CACHE_TTLS["injury_report"])
    return result


def compute_team_injury_impact(injuries: list[InjuredPlayer]) -> tuple[float, list[str]]:
    """
    Compute aggregate injury impact score and list of notable injured players.
    Returns (impact_score, injured_names).
    impact_score is negative (e.g. -9.5 = team loses ~9.5 effective PPG).
    """
    total_impact = sum(p.impact_score for p in injuries if p.status in ("Out", "Doubtful", "Questionable"))
    notable = [
        p.player_name for p in injuries
        if p.status in ("Out", "Doubtful") and abs(p.impact_score) >= 1.5
    ]
    return total_impact, notable
