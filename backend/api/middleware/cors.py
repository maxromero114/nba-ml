from fastapi.middleware.cors import CORSMiddleware
from backend.config import settings


def add_cors_middleware(app):
    """
    Register CORS middleware.
    Slot for future auth middleware goes here — add it after CORS.
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
