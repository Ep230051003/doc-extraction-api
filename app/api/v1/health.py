from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_storage_service
from app.db.session import get_db
from app.schemas.invoice import HealthResponse
from app.services.s3_storage import S3StorageService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    response: Response,
    db: Session = Depends(get_db),
    storage: S3StorageService = Depends(get_storage_service),
) -> HealthResponse:
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    storage_ok = storage.check_health()
    overall = "ok" if (db_ok and storage_ok) else "degraded"

    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status=overall,
        database="ok" if db_ok else "error",
        storage="ok" if storage_ok else "error",
    )
