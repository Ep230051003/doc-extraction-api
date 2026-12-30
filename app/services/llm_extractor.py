import re
from typing import Any

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.core.config import VALID_THINKING_LEVELS, Settings
from app.schemas.invoice import ExtractedInvoice, ExtractionOutcome
from app.services.validator import validate_invoice

SYSTEM_INSTRUCTION = """You are a high-precision financial document extraction engine.
Extract invoice fields strictly from the provided invoice text.
Rules:
1. Never invent line items, tax rates, or numbers that are not in the document.
2. Convert dates to strict ISO 8601 format (YYYY-MM-DD).
3. Use 3-letter ISO 4217 currency codes (USD, EUR, INR, GBP, etc.).
4. Ensure numeric values are plain numbers without currency symbols or commas.
5. Ensure line item totals sum to subtotal, and subtotal + tax_amount equals total_amount.
6. If a document states zero tax or has no tax line, set tax_amount to 0.0."""

RETRYABLE_STATUS_CODES = [408, 500, 502, 503, 504]


class ExtractionError(RuntimeError):
    """Raised when the LLM call fails or cannot return valid JSON."""


class RateLimitExtractionError(ExtractionError):
    """Raised when the LLM API returns HTTP 429 or quota exhaustion."""


class ExtractionTimeoutError(ExtractionError):
    """Raised when the LLM API request exceeds the configured timeout."""


def _is_rate_limit_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code == 429 or type(exc).__name__ == "RateLimitError":
        return True
    msg = str(exc).upper()
    return (
        "RESOURCE_EXHAUSTED" in msg
        or "TOO_MANY_REQUESTS" in msg
        or "RATE LIMIT" in msg
        or bool(re.search(r"\b429\b", msg))
    )


def _is_timeout_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in {408, 504} or "TIMEOUT" in type(exc).__name__.upper():
        return True
    msg = str(exc).upper()
    return "TIMED OUT" in msg or "DEADLINE_EXCEEDED" in msg


def _build_client(
    settings: Settings,
    *,
    request_timeout_sec: float,
    http_retry_attempts: int,
) -> genai.Client:
    # Exclude 429 so daily quota exhaustion fails fast instead of sleeping on
    # long Retry-After headers inside SDK retry loops.
    http_options = types.HttpOptions(
        timeout=int(request_timeout_sec * 1000),  # milliseconds
        retry_options=types.HttpRetryOptions(
            attempts=http_retry_attempts,
            initial_delay=1.0,
            max_delay=15.0,
            jitter=1.0,
            http_status_codes=RETRYABLE_STATUS_CODES,
        ),
    )
    return genai.Client(api_key=settings.gemini_api_key, http_options=http_options)


class LLMInvoiceExtractor:
    def __init__(
        self,
        settings: Settings,
        client: Any | None = None,
        max_retries: int = 1,
        thinking_level: str | None = None,
        request_timeout_sec: float | None = None,
        http_retry_attempts: int | None = None,
    ) -> None:
        self.model_name = settings.gemini_model
        self.max_retries = max_retries

        resolved_timeout = (
            settings.gemini_request_timeout_sec
            if request_timeout_sec is None
            else request_timeout_sec
        )
        if resolved_timeout <= 0:
            raise ValueError("request_timeout_sec must be greater than 0.")
        self.request_timeout_sec = resolved_timeout

        resolved_attempts = (
            settings.gemini_http_retry_attempts
            if http_retry_attempts is None
            else http_retry_attempts
        )
        if resolved_attempts < 0:
            raise ValueError("http_retry_attempts cannot be negative.")
        self.http_retry_attempts = resolved_attempts

        resolved_thinking = (
            settings.gemini_thinking_level if thinking_level is None else thinking_level
        )
        if resolved_thinking is not None:
            resolved_thinking = resolved_thinking.strip().lower() or None
        if resolved_thinking is not None and resolved_thinking not in VALID_THINKING_LEVELS:
            allowed = ", ".join(sorted(VALID_THINKING_LEVELS))
            raise ValueError(f"Invalid thinking_level '{resolved_thinking}'. Allowed: {allowed}")
        self.thinking_level = resolved_thinking

        if client is not None:
            self._client = client
        else:
            self._client = _build_client(
                settings,
                request_timeout_sec=self.request_timeout_sec,
                http_retry_attempts=self.http_retry_attempts,
            )

        self._response_format = {
            "type": "text",
            "mime_type": "application/json",
            "schema": ExtractedInvoice.model_json_schema(),
        }

    def _call_gemini(self, prompt: str) -> str:
        # Newer Gemini models may ignore custom temperature and rely primarily on
        # schema constraints and deterministic validation.
        gen_config: dict[str, Any] = {"temperature": 0.0}
        if self.thinking_level is not None:
            gen_config["thinking_level"] = self.thinking_level

        try:
            interaction = self._client.interactions.create(
                model=self.model_name,
                system_instruction=SYSTEM_INSTRUCTION,
                input=prompt,
                store=False,
                generation_config=gen_config,
                response_format=self._response_format,
            )
        except Exception as exc:
            if _is_rate_limit_error(exc):
                raise RateLimitExtractionError(
                    f"Gemini rate limit or quota exceeded: {exc}"
                ) from exc
            if _is_timeout_error(exc):
                raise ExtractionTimeoutError(
                    f"Gemini request timed out after {self.request_timeout_sec}s: {exc}"
                ) from exc
            raise ExtractionError(f"Gemini API call failed: {exc}") from exc

        output_text = getattr(interaction, "output_text", None)
        if not output_text or not output_text.strip():
            raise ExtractionError("Gemini returned an empty response.")
        return output_text

    def _build_initial_prompt(self, document_text: str) -> str:
        return (
            "Extract all structured invoice fields from the following PDF text.\n\n"
            f"=== INVOICE TEXT START ===\n{document_text}\n=== INVOICE TEXT END ==="
        )

    def _build_retry_prompt(
        self,
        document_text: str,
        previous_output: str,
        errors: list[str],
    ) -> str:
        bullet_errors = "\n".join(f"- {err}" for err in errors)
        return (
            "Your previous invoice extraction failed deterministic validation.\n"
            "Re-read the original invoice text carefully and return a corrected JSON object "
            "that resolves every error listed below.\n\n"
            f"=== VALIDATION ERRORS ===\n{bullet_errors}\n\n"
            f"=== PREVIOUS EXTRACTION ===\n{previous_output}\n\n"
            f"=== ORIGINAL INVOICE TEXT ===\n{document_text}\n=== END ==="
        )

    def extract_and_validate(self, document_text: str) -> ExtractionOutcome:
        prompt = self._build_initial_prompt(document_text)
        last_raw_output = ""
        last_extracted: ExtractedInvoice | None = None
        last_errors: list[str] = []

        for attempt in range(self.max_retries + 1):
            raw_output = self._call_gemini(prompt)
            last_raw_output = raw_output

            try:
                extracted = ExtractedInvoice.model_validate_json(raw_output)
                last_extracted = extracted
            except ValidationError as exc:
                last_errors = [f"JSON schema validation error: {exc}"]
                if attempt < self.max_retries:
                    prompt = self._build_retry_prompt(document_text, last_raw_output, last_errors)
                    continue
                raise ExtractionError(
                    f"Model output failed schema parsing after {attempt} retries: {exc}"
                ) from exc

            validation = validate_invoice(extracted)
            if validation.is_valid:
                status = "passed" if attempt == 0 else "passed_after_retry"
                return ExtractionOutcome(
                    extracted=extracted,
                    validation_status=status,
                    validation_errors=[],
                    parsed_date=validation.parsed_date,
                    retry_count=attempt,
                    model_name=self.model_name,
                )

            last_errors = validation.errors
            if attempt < self.max_retries:
                prompt = self._build_retry_prompt(document_text, last_raw_output, last_errors)

        assert last_extracted is not None
        return ExtractionOutcome(
            extracted=last_extracted,
            validation_status="failed",
            validation_errors=last_errors,
            parsed_date=validate_invoice(last_extracted).parsed_date,
            retry_count=self.max_retries,
            model_name=self.model_name,
        )