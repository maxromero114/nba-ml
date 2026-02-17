import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.config import settings
from backend.data.cache import init_cache, get_cache
from backend.data.pipeline import run_pipeline
from backend.models import ml_model
from backend.api.routes import games, predictions, health
from backend.api.middleware.cors import add_cors_middleware

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── STARTUP ──
    logger.info("NBA Predictor starting up...")

    # Initialize cache
    init_cache(settings.cache_dir)
    logger.info(f"Cache initialized at {settings.cache_dir}")

    # Load ML model
    loaded = ml_model.load_model()
    if not loaded:
        logger.warning("Running in statistical-only mode (no ML model)")

    # Run data pipeline (fetch today's games + predictions)
    logger.info("Running startup pipeline...")
    result = await run_pipeline()
    logger.info(f"Startup pipeline complete: {result}")

    logger.info("NBA Predictor ready!")
    yield

    # ── SHUTDOWN ──
    logger.info("Shutting down...")
    get_cache().close()


app = FastAPI(
    title="NBA Game Predictor API",
    description="Advanced NBA game outcome predictions using hybrid statistical + ML models",
    version="1.0.0",
    lifespan=lifespan,
)

# Middleware
add_cors_middleware(app)

# API Routers
app.include_router(health.router, prefix="/api/v1")
app.include_router(games.router, prefix="/api/v1")
app.include_router(predictions.router, prefix="/api/v1")


@app.get("/api")
async def api_root():
    return {
        "name": "NBA Game Predictor API",
        "version": "1.0.0",
        "docs": "/docs",
        "status": "/api/v1/health",
    }


# Serve frontend static files (in production)
if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")

    @app.get("/", include_in_schema=False)
    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_frontend(full_path: str = ""):
        # Don't intercept API routes
        if full_path.startswith("api/") or full_path == "docs" or full_path == "openapi.json":
            from fastapi import HTTPException
            raise HTTPException(status_code=404)
        index = FRONTEND_DIR / "index.html"
        if index.exists():
            return FileResponse(str(index))
        return {"error": "Frontend not found"}
