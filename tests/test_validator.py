import json
from datetime import date
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.schemas.invoice import ExtractedInvoice, ExtractedLineItem
from app.services.llm_extractor import (
    ExtractionTimeoutError,
    LLMInvoiceExtractor,
    RateLimitExtractionError,
)
from app.services.validator import validate_invoice


def _valid_invoice() -> ExtractedInvoice:
    return ExtractedInvoice(
        vendor="Northstar Analytics LLC",
        invoice_number="NS-2026-1042",
        date="2026-12-20",
        currency="USD",
        line_items=[
            ExtractedLineItem(
                description="Data Warehouse Architecture",
                quantity=4,
                unit_price=250.0,
                line_total=1000.0,
            ),
            ExtractedLineItem(
                description="BI Dashboard Setup",
                quantity=2,
                unit_price=300.0,
                line_total=600.0,
            ),
        ],
        subtotal=1600.0,
        tax_amount=128.0,
        total_amount=1728.0,
    )


def test_validate_invoice_passes_for_consistent_invoice() -> None:
    result = validate_invoice(_valid_invoice())
    assert result.is_valid is True
    assert result.errors == []
    assert result.parsed_date == date(2026, 12, 20)


def test_validate_invoice_catches_subtotal_and_total_mismatch() -> None:
    broken = _valid_invoice().model_copy(
        update={"subtotal": 1500.0, "total_amount": 1700.0},
    )
    result = validate_invoice(broken)
    assert result.is_valid is False
    assert any("Line items sum" in err for err in result.errors)
    assert any("Subtotal" in err for err in result.errors)


def test_validate_invoice_catches_line_item_math_mismatch() -> None:
    broken = _valid_invoice().model_copy(
        update={
            "line_items": [
                ExtractedLineItem(
                    description="Consulting",
                    quantity=3,
                    unit_price=100.0,
                    line_total=350.0,
                )
            ],
            "subtotal": 350.0,
            "tax_amount": 0.0,
            "total_amount": 350.0,
        }
    )
    result = validate_invoice(broken)
    assert result.is_valid is False
    assert any("math mismatch" in err for err in result.errors)


def test_validate_invoice_catches_invalid_date_and_currency() -> None:
    broken = _valid_invoice().model_copy(
        update={"date": "2026-02-30", "currency": "US", "tax_amount": -5.0},
    )
    result = validate_invoice(broken)
    assert result.is_valid is False
    assert result.parsed_date is None
    assert len(result.errors) >= 3


def test_validate_invoice_allows_rounding_within_tolerance() -> None:
    invoice = ExtractedInvoice(
        vendor="Rounding Co",
        invoice_number="RND-01",
        date="2026-11-15",
        currency="EUR",
        line_items=[
            ExtractedLineItem(
                description="API Usage",
                quantity=3,
                unit_price=33.33,
                line_total=100.0,
            )
        ],
        subtotal=100.0,
        tax_amount=19.0,
        total_amount=119.0,
    )
    result = validate_invoice(invoice)
    assert result.is_valid is True


class _FakeInteractionsAPI:
    def __init__(self, responses: list[dict]) -> None:
        self._responses = responses
        self.prompts: list[str] = []

    def create(self, **kwargs) -> SimpleNamespace:
        self.prompts.append(kwargs["input"])
        payload = self._responses[len(self.prompts) - 1]
        return SimpleNamespace(output_text=json.dumps(payload))


def test_llm_extractor_recovers_on_retry(test_settings: Settings) -> None:
    bad_first = _valid_invoice().model_copy(update={"total_amount": 9999.0}).model_dump()
    fixed_second = _valid_invoice().model_dump()

    fake_api = _FakeInteractionsAPI([bad_first, fixed_second])
    fake_client = SimpleNamespace(interactions=fake_api)

    extractor = LLMInvoiceExtractor(test_settings, client=fake_client, max_retries=1)
    outcome = extractor.extract_and_validate("Invoice text here")

    assert outcome.validation_status == "passed_after_retry"
    assert outcome.retry_count == 1
    assert outcome.validation_errors == []
    assert len(fake_api.prompts) == 2
    assert "VALIDATION ERRORS" in fake_api.prompts[1]
    assert "9999.00" in fake_api.prompts[1]


def test_llm_extractor_returns_failed_when_retry_still_invalid(
    test_settings: Settings,
) -> None:
    still_bad = _valid_invoice().model_copy(update={"total_amount": 9999.0}).model_dump()
    fake_api = _FakeInteractionsAPI([still_bad, still_bad])
    fake_client = SimpleNamespace(interactions=fake_api)

    extractor = LLMInvoiceExtractor(test_settings, client=fake_client, max_retries=1)
    outcome = extractor.extract_and_validate("Invoice text here")

    assert outcome.validation_status == "failed"
    assert outcome.retry_count == 1
    assert len(outcome.validation_errors) >= 1

def test_llm_extractor_passes_thinking_level_when_set(test_settings: Settings) -> None:
    captured_configs: list[dict] = []

    class _CapturingInteractions:
        def create(self, **kwargs) -> SimpleNamespace:
            captured_configs.append(kwargs["generation_config"])
            return SimpleNamespace(output_text=json.dumps(_valid_invoice().model_dump()))

    fake_client = SimpleNamespace(interactions=_CapturingInteractions())

    default_extractor = LLMInvoiceExtractor(test_settings, client=fake_client)
    default_extractor.extract_and_validate("Invoice text")
    assert "thinking_level" not in captured_configs[0]

    minimal_extractor = LLMInvoiceExtractor(
        test_settings,
        client=fake_client,
        thinking_level="minimal",
    )
    minimal_extractor.extract_and_validate("Invoice text")
    assert captured_configs[1]["thinking_level"] == "minimal"


def test_llm_extractor_rejects_invalid_thinking_level(test_settings: Settings) -> None:
    fake_client = SimpleNamespace(interactions=_FakeInteractionsAPI([]))
    with pytest.raises(ValueError, match="Invalid thinking_level"):
        LLMInvoiceExtractor(test_settings, client=fake_client, thinking_level="ultra")


def test_llm_extractor_classifies_rate_limit_error(test_settings: Settings) -> None:
    class _RateLimitedInteractions:
        def create(self, **kwargs) -> SimpleNamespace:
            raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")

    fake_client = SimpleNamespace(interactions=_RateLimitedInteractions())
    extractor = LLMInvoiceExtractor(test_settings, client=fake_client)
    with pytest.raises(RateLimitExtractionError):
        extractor.extract_and_validate("Invoice text")


def test_llm_extractor_classifies_timeout_error(test_settings: Settings) -> None:
    class _TimeoutInteractions:
        def create(self, **kwargs) -> SimpleNamespace:
            raise TimeoutError("request timed out")

    fake_client = SimpleNamespace(interactions=_TimeoutInteractions())
    extractor = LLMInvoiceExtractor(test_settings, client=fake_client, request_timeout_sec=12.0)
    with pytest.raises(ExtractionTimeoutError, match="12.0s"):
        extractor.extract_and_validate("Invoice text")