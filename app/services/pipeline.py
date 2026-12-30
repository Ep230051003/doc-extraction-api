import logging
import time
import uuid
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.db.models import Invoice, InvoiceLineItem
from app.db.repository import create_invoice
from app.services.llm_extractor import LLMInvoiceExtractor
from app.services.pdf_parser import PDFParseError, extract_text_from_pdf_bytes
from app.services.s3_storage import S3StorageService
from app.services.validator import to_decimal

logger = logging.getLogger(__name__)
FOUR_PLACES = Decimal("0.0001")


def _to_quantity_decimal(value: float | int | str | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value)).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None


class InvoiceExtractionPipeline:
    def __init__(
        self,
        *,
        db: Session,
        storage: S3StorageService,
        extractor: LLMInvoiceExtractor,
    ) -> None:
        self.db = db
        self.storage = storage
        self.extractor = extractor

    def process_invoice(self, *, filename: str, pdf_bytes: bytes) -> Invoice:
        start = time.perf_counter()
        invoice_id = uuid.uuid4()

        # 1. Upload raw PDF to private B2 bucket (raw/)
        raw_s3_key = self.storage.upload_raw_pdf(invoice_id, filename, pdf_bytes)
        logger.info("Uploaded raw PDF | invoice_id=%s key=%s", invoice_id, raw_s3_key)

        # 2. Extract text with PyMuPDF (clean up raw upload if PDF is unreadable/corrupt)
        try:
            document_text = extract_text_from_pdf_bytes(pdf_bytes)
        except PDFParseError:
            try:
                self.storage.delete_object(raw_s3_key)
            except Exception:
                logger.warning("Cleanup failed for unreadable raw PDF key=%s", raw_s3_key)
            raise

        # 3. Extract structured fields with Gemini + deterministic validation (+1 retry)
        outcome = self.extractor.extract_and_validate(document_text)
        extracted = outcome.extracted
        latency_ms = int((time.perf_counter() - start) * 1000)

        # 4. Save extracted JSON artifact to B2 (extracted/)
        extracted_artifact = {
            "invoice_id": str(invoice_id),
            "filename": filename,
            "raw_s3_key": raw_s3_key,
            "validation_status": outcome.validation_status,
            "validation_errors": outcome.validation_errors,
            "retry_count": outcome.retry_count,
            "latency_ms": latency_ms,
            "model_name": outcome.model_name,
            "extracted": extracted.model_dump(mode="json"),
        }
        extracted_s3_key = self.storage.upload_extracted_json(invoice_id, extracted_artifact)

        # 5. Persist normalized rows to PostgreSQL
        normalized_currency = (
            extracted.currency.strip().upper()[:10] if extracted.currency else None
        )
        invoice_model = Invoice(
            id=invoice_id,
            filename=filename,
            raw_s3_key=raw_s3_key,
            extracted_s3_key=extracted_s3_key,
            vendor=extracted.vendor.strip() if extracted.vendor else None,
            invoice_number=extracted.invoice_number.strip() if extracted.invoice_number else None,
            invoice_date=outcome.parsed_date,
            currency=normalized_currency,
            subtotal=to_decimal(extracted.subtotal),
            tax_amount=to_decimal(extracted.tax_amount),
            total_amount=to_decimal(extracted.total_amount),
            validation_status=outcome.validation_status,
            validation_errors=outcome.validation_errors,
            retry_count=outcome.retry_count,
            latency_ms=latency_ms,
            model_name=outcome.model_name,
            raw_extracted_payload=extracted.model_dump(mode="json"),
        )

        line_item_models = [
            InvoiceLineItem(
                description=item.description.strip(),
                quantity=_to_quantity_decimal(item.quantity),
                unit_price=to_decimal(item.unit_price),
                line_total=to_decimal(item.line_total) or Decimal("0.00"),
            )
            for item in extracted.line_items
        ]

        saved_invoice = create_invoice(
            self.db,
            invoice=invoice_model,
            line_items=line_item_models,
        )
        logger.info(
            "Processed invoice | invoice_id=%s status=%s retries=%d latency_ms=%d",
            saved_invoice.id,
            saved_invoice.validation_status,
            saved_invoice.retry_count,
            saved_invoice.latency_ms,
        )
        return saved_invoice
