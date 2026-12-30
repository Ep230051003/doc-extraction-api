from functools import lru_cache

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.services.llm_extractor import LLMInvoiceExtractor
from app.services.pipeline import InvoiceExtractionPipeline
from app.services.s3_storage import S3StorageService


@lru_cache
def _cached_storage_service() -> S3StorageService:
    return S3StorageService(get_settings())


@lru_cache
def _cached_llm_extractor() -> LLMInvoiceExtractor:
    return LLMInvoiceExtractor(get_settings())


def get_storage_service() -> S3StorageService:
    return _cached_storage_service()


def get_llm_extractor() -> LLMInvoiceExtractor:
    return _cached_llm_extractor()


def get_extraction_pipeline(
    db: Session = Depends(get_db),
    storage: S3StorageService = Depends(get_storage_service),
    extractor: LLMInvoiceExtractor = Depends(get_llm_extractor),
) -> InvoiceExtractionPipeline:
    return InvoiceExtractionPipeline(db=db, storage=storage, extractor=extractor)
