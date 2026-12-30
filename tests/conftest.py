import pymupdf
import pytest

from app.core.config import Settings


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        postgres_user="test_user",
        postgres_password="test_password",
        postgres_db="test_db",
        s3_endpoint_url="https://s3.eu-central-003.backblazeb2.com",
        s3_region="eu-central-003",
        s3_bucket_name="test-invoice-bucket",
        s3_access_key_id="test-key-id",
        s3_secret_access_key="test-secret-key",
        gemini_api_key="test-gemini-key",
        gemini_model="gemini-3.5-flash-lite",
    )


@pytest.fixture
def sample_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    text = (
        "NORTHSTAR ANALYTICS LLC\n"
        "Invoice Number: NS-2026-1042\n"
        "Date: 2026-12-20\n"
        "Currency: USD\n\n"
        "Item Description               Qty   Unit Price   Line Total\n"
        "Data Warehouse Architecture      4       250.00      1000.00\n"
        "BI Dashboard Setup               2       300.00       600.00\n\n"
        "Subtotal: 1600.00\n"
        "Tax: 128.00\n"
        "Total: 1728.00\n"
    )
    page.insert_text((50, 60), text, fontname="cour", fontsize=10)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes
