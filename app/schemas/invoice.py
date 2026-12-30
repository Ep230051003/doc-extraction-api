import uuid
from datetime import date as DateType
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# --- 1. LLM Structured Output Schemas (sent to Gemini as JSON Schema) ---


class ExtractedLineItem(BaseModel):
    description: str = Field(
        description="Item or service description as written on the invoice.",
    )
    quantity: float | None = Field(
        default=None,
        description="Quantity billed for this line item, or null if not listed.",
    )
    unit_price: float | None = Field(
        default=None,
        description="Price per unit for this line item, or null if not listed.",
    )
    line_total: float = Field(
        description="Total amount for this line item as a plain number (no currency symbols).",
    )


class ExtractedInvoice(BaseModel):
    vendor: str | None = Field(
        default=None,
        description="Name of the company or person issuing the invoice.",
    )
    invoice_number: str | None = Field(
        default=None,
        description="Unique invoice identifier or number.",
    )
    date: str | None = Field(
        default=None,
        description="Invoice issue date in strict ISO 8601 format YYYY-MM-DD, or null if missing.",
    )
    currency: str | None = Field(
        default=None,
        description="3-letter ISO 4217 currency code (e.g., USD, EUR, INR, GBP).",
    )
    line_items: list[ExtractedLineItem] = Field(
        default_factory=list,
        description="All billed line items listed on the invoice.",
    )
    subtotal: float | None = Field(
        default=None,
        description="Invoice subtotal before tax as a plain number.",
    )
    tax_amount: float | None = Field(
        default=None,
        description=(
        "Total tax amount as a plain number. Use 0.0 if explicitly zero or no tax applies."
        ),
    )
    total_amount: float | None = Field(
        default=None,
        description="Final total amount due (subtotal + tax) as a plain number.",
    )


# --- 2. Deterministic Validation Result ---


ValidationStatus = Literal["passed", "passed_after_retry", "failed"]


class ValidationResult(BaseModel):
    is_valid: bool
    errors: list[str] = Field(default_factory=list)
    parsed_date: DateType | None = None


class ExtractionOutcome(BaseModel):
    extracted: ExtractedInvoice
    validation_status: ValidationStatus
    validation_errors: list[str] = Field(default_factory=list)
    parsed_date: DateType | None = None
    retry_count: int = 0
    model_name: str


# --- 3. FastAPI Response Schemas (used in Phase 4) ---


class LineItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    description: str
    quantity: Decimal | None
    unit_price: Decimal | None
    line_total: Decimal


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    raw_s3_key: str
    extracted_s3_key: str
    vendor: str | None
    invoice_number: str | None
    invoice_date: DateType | None
    currency: str | None
    subtotal: Decimal | None
    tax_amount: Decimal | None
    total_amount: Decimal | None
    validation_status: str
    validation_errors: list[str]
    retry_count: int
    latency_ms: int
    model_name: str
    created_at: datetime
    line_items: list[LineItemResponse] = Field(default_factory=list)
    presigned_pdf_url: str | None = None


class InvoiceSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    vendor: str | None
    invoice_number: str | None
    invoice_date: DateType | None
    currency: str | None
    total_amount: Decimal | None
    validation_status: str
    retry_count: int
    latency_ms: int
    created_at: datetime


class InvoiceListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[InvoiceSummaryResponse]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "error"]
    storage: Literal["ok", "error"]
