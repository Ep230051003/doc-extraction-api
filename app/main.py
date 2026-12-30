from fastapi import FastAPI

from app.api.v1.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title="Cloud Document Extraction & Validation API",
        description=(
            "Extracts structured invoice data from PDFs using Gemini structured outputs, "
            "validates arithmetic & date consistency deterministically with automated retry, "
            "and stores artifacts in S3-compatible storage (Backblaze B2) and PostgreSQL."
        ),
        version="1.0.0",
    )

    application.include_router(health_router)
    application.include_router(api_router, prefix="/api/v1")
    return application


app = create_app()
