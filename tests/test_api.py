import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_extraction_pipeline, get_storage_service
from app.api.v1 import invoices as invoices_module
from app.db.session import get_db
from app.main import app
from app.services.llm_extractor import ExtractionTimeoutError, RateLimitExtractionError
from app.services.pdf_parser import EmptyPDFError


def _make_fake_invoice(invoice_id: uuid.UUID | None = None) -> SimpleNamespace:
    inv_id = invoice_id or uuid.uuid4()
    return SimpleNamespace(
        id=inv_id,
        filename="sample.pdf",
        raw_s3_key=f"raw/{inv_id}/sample.pdf",
        extracted_s3_key=f"extracted/{inv_id}.json",
        vendor="Northstar Analytics LLC",
        invoice_number="NS-2026-1042",
        invoice_date=date(2026, 12, 20),
        currency="USD",
        subtotal=Decimal("1600.00"),
        tax_amount=Decimal("128.00"),
        total_amount=Decimal("1728.00"),
        validation_status="passed",
        validation_errors=[],
        retry_count=0,
        latency_ms=850,
        model_name="gemini-3.5-flash-lite",
        created_at=datetime.now(UTC),
        line_items=[
            SimpleNamespace(
                id=1,
                description="Data Warehouse Architecture",
                quantity=Decimal("4.0000"),
                unit_price=Decimal("250.00"),
                line_total=Decimal("1000.00"),
            )
        ],
    )


class _FakeDB:
    def __init__(self, *, healthy: bool = True) -> None:
        self.healthy = healthy

    def execute(self, _stmt) -> int:
        if not self.healthy:
            raise RuntimeError("DB down")
        return 1


class _FakeStorage:
    def __init__(self, *, healthy: bool = True) -> None:
        self.healthy = healthy

    def check_health(self) -> bool:
        return self.healthy

    def generate_presigned_download_url(self, key: str) -> str:
        return f"https://s3.example.com/bucket/{key}?signed=1"


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def test_health_ok_and_degraded() -> None:
    app.dependency_overrides[get_db] = lambda: _FakeDB(healthy=True)
    app.dependency_overrides[get_storage_service] = lambda: _FakeStorage(healthy=True)
    client = TestClient(app)

    res_ok = client.get("/health")
    assert res_ok.status_code == 200
    assert res_ok.json() == {"status": "ok", "database": "ok", "storage": "ok"}

    app.dependency_overrides[get_storage_service] = lambda: _FakeStorage(healthy=False)
    res_bad = client.get("/health")
    assert res_bad.status_code == 503
    assert res_bad.json() == {"status": "degraded", "database": "ok", "storage": "error"}


def test_extract_rejects_non_pdf_and_fake_header() -> None:
    app.dependency_overrides[get_extraction_pipeline] = lambda: SimpleNamespace()
    client = TestClient(app)

    res_ext = client.post(
        "/api/v1/extract",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert res_ext.status_code == 400

    res_header = client.post(
        "/api/v1/extract",
        files={"file": ("fake.pdf", b"NOT_A_PDF", "application/pdf")},
    )
    assert res_header.status_code == 400


def test_extract_returns_422_on_unreadable_pdf(sample_pdf_bytes: bytes) -> None:
    class _FailingPipeline:
        def process_invoice(self, *, filename: str, pdf_bytes: bytes):
            raise EmptyPDFError("No extractable text found.")

    app.dependency_overrides[get_extraction_pipeline] = lambda: _FailingPipeline()
    client = TestClient(app)

    res = client.post(
        "/api/v1/extract",
        files={"file": ("scanned.pdf", sample_pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 422


def test_extract_success(sample_pdf_bytes: bytes) -> None:
    fake_inv = _make_fake_invoice()

    class _SuccessPipeline:
        def process_invoice(self, *, filename: str, pdf_bytes: bytes):
            return fake_inv

    app.dependency_overrides[get_extraction_pipeline] = lambda: _SuccessPipeline()
    client = TestClient(app)

    res = client.post(
        "/api/v1/extract",
        files={"file": ("sample.pdf", sample_pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["id"] == str(fake_inv.id)
    assert body["vendor"] == "Northstar Analytics LLC"
    assert body["validation_status"] == "passed"
    assert body["retry_count"] == 0
    assert len(body["line_items"]) == 1


def test_list_and_get_invoice_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_inv = _make_fake_invoice()
    app.dependency_overrides[get_db] = lambda: _FakeDB()
    app.dependency_overrides[get_storage_service] = lambda: _FakeStorage()

    monkeypatch.setattr(
        invoices_module,
        "list_invoices",
        lambda db, limit, offset, validation_status: ([fake_inv], 1),
    )
    monkeypatch.setattr(
        invoices_module,
        "get_invoice_by_id",
        lambda db, inv_id: fake_inv if inv_id == fake_inv.id else None,
    )

    client = TestClient(app)

    res_list = client.get("/api/v1/invoices?limit=10&offset=0")
    assert res_list.status_code == 200
    assert res_list.json()["total"] == 1

    res_detail = client.get(f"/api/v1/invoices/{fake_inv.id}")
    assert res_detail.status_code == 200
    assert res_detail.json()["presigned_pdf_url"].startswith("https://s3.example.com/")

    res_missing = client.get(f"/api/v1/invoices/{uuid.uuid4()}")
    assert res_missing.status_code == 404

@pytest.mark.parametrize(
    ("exc", "expected_status"),
    [
        (RateLimitExtractionError("quota exceeded"), 429),
        (ExtractionTimeoutError("timed out"), 504),
    ],
)
def test_extract_maps_rate_limit_and_timeout_status_codes(
    sample_pdf_bytes: bytes,
    exc: Exception,
    expected_status: int,
) -> None:
    class _FailingPipeline:
        def process_invoice(self, *, filename: str, pdf_bytes: bytes):
            raise exc

    app.dependency_overrides[get_extraction_pipeline] = lambda: _FailingPipeline()
    client = TestClient(app)

    res = client.post(
        "/api/v1/extract",
        files={"file": ("sample.pdf", sample_pdf_bytes, "application/pdf")},
    )
    assert res.status_code == expected_status