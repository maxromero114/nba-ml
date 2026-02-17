from fastapi import APIRouter, HTTPException, BackgroundTasks, Query
from backend.data.cache import get_cache
from backend.data.pipeline import run_pipeline
from backend.schemas.api import GamePredictionOut

router = APIRouter(prefix="/games", tags=["games"])


def _get_cached_predictions() -> list[dict]:
    return get_cache().get("predictions_today") or []


@router.get("/today", response_model=list[GamePredictionOut])
async def get_games_today(
    background_tasks: BackgroundTasks,
    force_refresh: bool = Query(False, description="Bypass cache and re-run pipeline"),
):
    """
    Returns all of today's game predictions.
    Results are cached for 6 hours. Pass ?force_refresh=true to bypass.
    """
    if force_refresh:
        await run_pipeline()

    predictions = _get_cached_predictions()
    return predictions


@router.get("/{game_id}", response_model=GamePredictionOut)
async def get_game_prediction(game_id: int):
    """
    Returns the full prediction detail for a single game by ID.
    """
    predictions = _get_cached_predictions()
    for pred in predictions:
        if pred.get("game_id") == game_id:
            return pred
    raise HTTPException(status_code=404, detail=f"Game {game_id} not found in today's predictions")
