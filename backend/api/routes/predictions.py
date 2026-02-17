from fastapi import APIRouter, BackgroundTasks
from backend.data.pipeline import run_pipeline, get_pipeline_status
from backend.models import ml_model
from backend.schemas.api import PipelineStatusOut, ModelInfoOut

router = APIRouter(prefix="/predictions", tags=["predictions"])


@router.post("/refresh", response_model=PipelineStatusOut)
async def refresh_predictions(background_tasks: BackgroundTasks):
    """
    Triggers a full data pipeline refresh in the background.
    Returns immediately with current status; poll /status for updates.
    """
    background_tasks.add_task(run_pipeline)
    return PipelineStatusOut(
        status="running",
        last_updated=None,
        game_count=0,
        message="Pipeline refresh started in background",
    )


@router.get("/status", response_model=PipelineStatusOut)
async def pipeline_status():
    """Returns the current pipeline status and last run info."""
    status = get_pipeline_status()
    return PipelineStatusOut(**status)


@router.get("/model-info", response_model=ModelInfoOut)
async def model_info():
    """Returns information about the loaded ML model."""
    return ModelInfoOut(**ml_model.get_model_info())
