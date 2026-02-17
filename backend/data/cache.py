import diskcache as dc
from typing import Any, Optional
import logging

logger = logging.getLogger(__name__)

CACHE_TTLS = {
    "schedule_today": 6 * 3600,          # 6 hours
    "team_advanced_stats": 24 * 3600,    # 24 hours
    "team_last10": 4 * 3600,             # 4 hours
    "team_home_split": 24 * 3600,        # 24 hours
    "team_away_split": 24 * 3600,        # 24 hours
    "predictions": 6 * 3600,             # 6 hours
    "league_averages": 7 * 24 * 3600,    # 7 days
    "historical_games": 30 * 24 * 3600,  # 30 days
    "injury_report": 2 * 3600,           # 2 hours — injuries change frequently
}


class AppCache:
    def __init__(self, cache_dir: str):
        self._disk = dc.Cache(cache_dir)
        self._memory: dict[str, Any] = {}

    def get(self, key: str) -> Optional[Any]:
        if key in self._memory:
            return self._memory[key]
        value = self._disk.get(key)
        if value is not None:
            self._memory[key] = value
        return value

    def set(self, key: str, value: Any, ttl: int) -> None:
        self._memory[key] = value
        self._disk.set(key, value, expire=ttl)

    def delete(self, key: str) -> None:
        self._memory.pop(key, None)
        self._disk.delete(key)

    def invalidate_prefix(self, prefix: str) -> None:
        keys_to_delete = [k for k in self._disk if str(k).startswith(prefix)]
        for k in keys_to_delete:
            self._disk.delete(k)
            self._memory.pop(k, None)
        logger.info(f"Invalidated {len(keys_to_delete)} cache keys with prefix '{prefix}'")

    def is_fresh(self, key: str) -> bool:
        return self._disk.get(key) is not None

    def close(self) -> None:
        self._disk.close()


# Module-level singleton — initialized in main.py lifespan
_cache_instance: Optional[AppCache] = None


def init_cache(cache_dir: str) -> AppCache:
    global _cache_instance
    _cache_instance = AppCache(cache_dir)
    return _cache_instance


def get_cache() -> AppCache:
    if _cache_instance is None:
        raise RuntimeError("Cache not initialized. Call init_cache() first.")
    return _cache_instance
