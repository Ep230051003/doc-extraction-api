import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_extraction_pipeline, get_storage_service
from app.db.repository import get_invoice_by_id, list_invoices
from app.db.session import get_db
from app.schemas.invoice import (
    InvoiceListResponse,
    InvoiceResponse,
    InvoiceSummaryResponse,
)
from app.services.llm_extractor import (
    ExtractionError,
    ExtractionTimeoutError,
    RateLimitExtractionError,
)
from app.services.pdf_parser import PDFParseError
from app.services.pipeline import InvoiceExtractionPipeline
from app.services.s3_storage import S3StorageService, StorageError

router = APIRouter(tags=["invoices"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


@router.post(
    "/extract",
    response_model=InvoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def extract_invoice(
    file: UploadFile = File(..., description="PDF invoice document to extract"),
    pipeline: InvoiceExtractionPipeline = Depends(get_extraction_pipeline),
) -> InvoiceResponse:
    filename = file.filename or "invoice.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf files are supported.",
        )

    pdf_bytes = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not pdf_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(pdf_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Uploaded PDF exceeds the 10 MB size limit.",
        )
    if not pdf_bytes.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match a valid PDF header.",
        )

    try:
        invoice = pipeline.process_invoice(filename=filename, pdf_bytes=pdf_bytes)
    except PDFParseError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except RateLimitExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except ExtractionTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(exc),
        ) from exc
    except (StorageError, ExtractionError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    return InvoiceResponse.model_validate(invoice)


@router.get("/invoices", response_model=InvoiceListResponse)
def get_invoices(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    validation_status: Literal["passed", "passed_after_retry", "failed"] | None = Query(
        default=None,
        description="Optional filter by validation status.",
    ),
    db: Session = Depends(get_db),
) -> InvoiceListResponse:
    items, total = list_invoices(
        db,
        limit=limit,
        offset=offset,
        validation_status=validation_status,
    )
    return InvoiceListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[InvoiceSummaryResponse.model_validate(item) for item in items],
    )


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
def get_invoice_detail(
    invoice_id: uuid.UUID,
    db: Session = Depends(get_db),
    storage: S3StorageService = Depends(get_storage_service),
) -> InvoiceResponse:
    invoice = get_invoice_by_id(db, invoice_id)
    if invoice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice '{invoice_id}' not found.",
        )

    try:
        presigned_url = storage.generate_presigned_download_url(invoice.raw_s3_key)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    response = InvoiceResponse.model_validate(invoice)
    return response.model_copy(update={"presigned_pdf_url": presigned_url})