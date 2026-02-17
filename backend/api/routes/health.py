from fastapi import APIRouter
from backend.data.cache import get_cache
from backend.models import ml_model
from backend.schemas.api import HealthOut, ReadinessOut

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthOut)
async def health():
    return HealthOut(status="ok", version="1.0.0")


@router.get("/ready", response_model=ReadinessOut)
async def readiness():
    cache_warm = get_cache().is_fresh("predictions_today")
    model_loaded = ml_model.is_loaded()
    return ReadinessOut(
        cache_warm=cache_warm,
        model_loaded=model_loaded,
        ready=cache_warm,  # model is optional (falls back to statistical)
    )
