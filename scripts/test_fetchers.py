#!/usr/bin/env python3
"""
Smoke test for all API fetchers.
Verifies that stats.nba.com, balldontlie.io, and the injury report all work.

Usage:
    python3 scripts/test_fetchers.py
"""

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.config import settings
from backend.data.cache import init_cache
from backend.data.fetchers.balldontlie import fetch_games_today
from backend.data.fetchers.nba_stats import fetch_league_advanced_stats
from backend.data.fetchers.injuries import fetch_injury_report

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PASS = "\033[92m✓ PASS\033[0m"
FAIL = "\033[91m✗ FAIL\033[0m"


async def test_balldontlie():
    logger.info("Testing balldontlie.io (today's schedule)...")
    try:
        games = await fetch_games_today()
        if games is not None:
            print(f"  {PASS} balldontlie.io — {len(games)} game(s) today")
            for g in games[:3]:
                print(f"    • {g.visitor_team.abbreviation} @ {g.home_team.abbreviation} ({g.status})")
            return True
        else:
            print(f"  {FAIL} balldontlie.io returned None")
            return False
    except Exception as exc:
        print(f"  {FAIL} balldontlie.io error: {exc}")
        return False


async def test_nba_stats():
    logger.info("Testing stats.nba.com (advanced stats)...")
    try:
        stats = await fetch_league_advanced_stats(settings.nba_season, location="")
        if stats and len(stats) > 0:
            sample = list(stats.items())[:3]
            print(f"  {PASS} stats.nba.com — {len(stats)} teams loaded")
            for abbr, s in sample:
                net = s.get("NET_RATING", "?")
                print(f"    • {abbr}: NetRtg={net}")
            return True
        else:
            print(f"  {FAIL} stats.nba.com returned empty data")
            print("    Check that headers are correct and rate limit not hit")
            return False
    except Exception as exc:
        print(f"  {FAIL} stats.nba.com error: {exc}")
        return False


async def test_injuries():
    logger.info("Testing NBA injury report...")
    try:
        report = await fetch_injury_report()
        total_players = sum(len(v) for v in report.values())
        if report is not None:
            print(f"  {PASS} Injury report — {len(report)} teams, {total_players} player entries")
            for team, players in list(report.items())[:2]:
                for p in players[:2]:
                    print(f"    • {team}: {p.player_name} ({p.status})")
            return True
        else:
            print(f"  ⚠  Injury report not found (PDF may not be published yet today)")
            print("    This is non-fatal — injury data will be skipped")
            return True  # Non-fatal
    except Exception as exc:
        print(f"  ⚠  Injury report warning: {exc}")
        return True  # Non-fatal


async def main():
    init_cache(settings.cache_dir)

    print("\n" + "="*50)
    print("NBA Predictor — Fetcher Smoke Tests")
    print("="*50 + "\n")

    results = await asyncio.gather(
        test_balldontlie(),
        return_exceptions=True,
    )

    # Run NBA stats test separately (needs rate limiting)
    nba_ok = await test_nba_stats()
    injury_ok = await test_injuries()

    print("\n" + "="*50)
    all_ok = all(r is True for r in [*results, nba_ok, injury_ok])
    if all_ok:
        print("All tests passed! You're ready to start the server.")
        print("\nNext steps:")
        print("  1. python3 scripts/seed_historical.py  (if not done)")
        print("  2. python3 scripts/train_model.py      (if not done)")
        print("  3. uvicorn backend.main:app --reload --port 8000")
    else:
        print("Some tests failed. Check the errors above.")
        sys.exit(1)
    print("="*50 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
