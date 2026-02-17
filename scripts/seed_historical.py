#!/usr/bin/env python3
"""
Seed historical NBA game data for ML model training.

Uses balldontlie.io free tier (games + teams only).
Derives team stats from game results — no paid stats API required.

For each game we compute rolling season stats up to that point:
  - Win% (W / G played)
  - Avg points scored (proxy for offensive rating)
  - Avg points allowed (proxy for defensive rating)
  - Point differential (proxy for net rating)
  - Home/road win% splits
  - Last-10 win%

Runtime: ~10-20 minutes.

Usage:
    python3 scripts/seed_historical.py
"""

import asyncio
import csv
import logging
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx

from backend.config import settings
from backend.data.cache import init_cache

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

BDL_BASE = "https://api.balldontlie.io/v1"
SEASONS = [2022, 2023, 2024]
OUTPUT_PATH = Path(settings.ml_artifacts_dir) / "historical_games.csv"
BDL_HEADERS = {"Authorization": settings.balldontlie_api_key} if settings.balldontlie_api_key else {}


async def bdl_get(client, path, params):
    for attempt in range(4):
        try:
            resp = await client.get(f"{BDL_BASE}{path}", params=params)
            if resp.status_code == 429:
                wait = 60 + attempt * 30
                logger.warning(f"Rate limited — waiting {wait}s...")
                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            if attempt == 3:
                raise
            logger.warning(f"Attempt {attempt+1} failed: {exc} — retrying in 5s")
            await asyncio.sleep(5)
    return {}


async def fetch_all_games(client, season):
    all_games = []
    cursor = None
    batch = 0
    while True:
        params = {"seasons[]": season, "per_page": 100}
        if cursor is not None:
            params["cursor"] = cursor

        data = await bdl_get(client, "/games", params)
        games = data.get("data", [])
        meta = data.get("meta", {})

        finished = [
            g for g in games
            if g.get("status", "").lower() == "final"
            and g.get("home_team_score") is not None
            and g.get("visitor_team_score") is not None
        ]
        all_games.extend(finished)
        batch += 1
        logger.info(f"  Batch {batch}: +{len(finished)} games (total: {len(all_games)})")

        next_cursor = meta.get("next_cursor")
        if not next_cursor or not games:
            break
        cursor = next_cursor
        await asyncio.sleep(1.1)

    all_games.sort(key=lambda g: g["date"])
    return all_games


def _update_stats(ts, pts_scored, pts_allowed, is_home):
    won = pts_scored > pts_allowed
    ts["pts"] += pts_scored
    ts["pts_allowed"] += pts_allowed
    ts["w"] += (1 if won else 0)
    ts["l"] += (0 if won else 1)
    if is_home:
        ts["home_w"] += (1 if won else 0)
        ts["home_l"] += (0 if won else 1)
    else:
        ts["away_w"] += (1 if won else 0)
        ts["away_l"] += (0 if won else 1)
    ts["last10"].append(1 if won else 0)


def default_ts():
    return {"w": 0, "l": 0, "pts": 0, "pts_allowed": 0,
            "home_w": 0, "home_l": 0, "away_w": 0, "away_l": 0, "last10": []}


def ts_stats(ts, is_home):
    g = ts["w"] + ts["l"]
    home_g = ts["home_w"] + ts["home_l"]
    away_g = ts["away_w"] + ts["away_l"]
    last10 = ts["last10"][-10:]
    avg_pts = ts["pts"] / g if g > 0 else 100.0
    avg_pa = ts["pts_allowed"] / g if g > 0 else 100.0
    return {
        "win_pct": ts["w"] / g if g > 0 else 0.5,
        "avg_pts": avg_pts,
        "avg_pts_allowed": avg_pa,
        "net_pts": avg_pts - avg_pa,
        "split_win_pct": (ts["home_w"] / home_g if home_g > 0 else 0.5) if is_home else (ts["away_w"] / away_g if away_g > 0 else 0.5),
        "last10_win_pct": sum(last10) / len(last10) if last10 else 0.5,
        "games_played": g,
    }


def compute_rolling_stats(games):
    team_stats = defaultdict(default_ts)
    rows = []

    for game in games:
        home_abbr = game["home_team"]["abbreviation"]
        away_abbr = game["visitor_team"]["abbreviation"]
        home_score = game["home_team_score"]
        away_score = game["visitor_team_score"]
        home_won = 1 if home_score > away_score else 0

        h = team_stats[home_abbr]
        a = team_stats[away_abbr]

        # Skip first 5 games per team (too noisy)
        if (h["w"] + h["l"]) < 5 or (a["w"] + a["l"]) < 5:
            _update_stats(h, home_score, away_score, is_home=True)
            _update_stats(a, away_score, home_score, is_home=False)
            continue

        h_stats = ts_stats(h, is_home=True)
        a_stats = ts_stats(a, is_home=False)

        row = {
            "game_id": game["id"],
            "game_date": game["date"][:10],
            "home_team": home_abbr,
            "away_team": away_abbr,
            "home_score": home_score,
            "away_score": away_score,
            "home_won": home_won,
            # Home team stats (prefixed)
            "home_win_pct": h_stats["win_pct"],
            "home_avg_pts": h_stats["avg_pts"],
            "home_avg_pts_allowed": h_stats["avg_pts_allowed"],
            "home_net_pts": h_stats["net_pts"],
            "home_split_win_pct": h_stats["split_win_pct"],
            "home_last10_win_pct": h_stats["last10_win_pct"],
            "home_games_played": h_stats["games_played"],
            # Away team stats (prefixed)
            "away_win_pct": a_stats["win_pct"],
            "away_avg_pts": a_stats["avg_pts"],
            "away_avg_pts_allowed": a_stats["avg_pts_allowed"],
            "away_net_pts": a_stats["net_pts"],
            "away_split_win_pct": a_stats["split_win_pct"],
            "away_last10_win_pct": a_stats["last10_win_pct"],
            "away_games_played": a_stats["games_played"],
        }
        rows.append(row)

        _update_stats(h, home_score, away_score, is_home=True)
        _update_stats(a, away_score, home_score, is_home=False)

    return rows


async def main():
    init_cache(settings.cache_dir)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    all_rows = []

    async with httpx.AsyncClient(headers=BDL_HEADERS, timeout=30) as client:
        for season in SEASONS:
            logger.info(f"\n{'='*50}")
            logger.info(f"Season {season} ({season}-{str(season+1)[-2:]})")
            logger.info(f"{'='*50}")

            games = await fetch_all_games(client, season)
            logger.info(f"Fetched {len(games)} finished games")

            if not games:
                logger.warning(f"No games found — skipping")
                continue

            rows = compute_rolling_stats(games)
            all_rows.extend(rows)
            logger.info(f"Generated {len(rows)} training rows")

    if not all_rows:
        logger.error("No data collected. Check BALLDONTLIE_API_KEY in .env")
        sys.exit(1)

    all_rows.sort(key=lambda r: r["game_date"])

    fieldnames = list(all_rows[0].keys())
    with open(OUTPUT_PATH, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)

    logger.info(f"\n✓ Done! {len(all_rows)} training rows saved to {OUTPUT_PATH}")
    logger.info("Next step: python3 scripts/train_model.py")


if __name__ == "__main__":
    asyncio.run(main())
