# Cloud Document Extraction & Validation API

A production-structured FastAPI backend that ingests PDF invoices, stores raw and extracted artifacts in private S3-compatible cloud storage (**Backblaze B2** via `boto3`, portable to AWS S3 / Cloudflare R2), extracts structured fields with **Gemini Structured Outputs** (`google-genai`), enforces **deterministic financial & date validation with automated 1× error-feedback retry**, and persists normalized relational records in **PostgreSQL 18 (Docker)**.

---

## Architecture

```text
POST /api/v1/extract (PDF upload)
        │
        ▼
┌───────────────────┐     raw/{id}/{filename}      ┌──────────────────────────┐
│   FastAPI API     │ ───────────────────────────► │ S3-Compatible Storage    │
│  (app/api/v1/)    │                              │ (Backblaze B2 / AWS S3)  │
└────────┬──────────┘                              └────────────▲─────────────┘
         │                                                      │
         ▼                                         extracted/{id}.json
┌───────────────────┐                                           │
│  PyMuPDF Parser   │  In-memory layout-sorted text extraction  │
└────────┬──────────┘                                           │
         │                                                      │
         ▼                                                      │
┌───────────────────┐     JSON Schema constrained output        │
│ Gemini Extractor  │ ◄────────────────────────────────┐        │
│  (google-genai)   │  HttpOptions timeout + fail-fast │ 1× retry with
└────────┬──────────┘  429 + optional thinking_level   │ exact validation
         │                                             │ errors
         ▼                                             │
┌───────────────────┐   Fail (attempt 0)               │
│   Deterministic   │ ─────────────────────────────────┘
│ Python Validator  │  Exact Decimal math + ISO date checks
└────────┬──────────┘
         │ Pass / Final Result
         ├──────────────────────────────────────────────────────┘
         ▼
┌───────────────────┐
│  PostgreSQL 18    │  Normalized `invoices` + `invoice_line_items` tables
│ (SQLAlchemy 2.0)  │  (Managed via Alembic migrations)
└───────────────────┘
```

---

## Key Engineering Features

* **Vendor-Agnostic S3 Storage (`boto3`):** Configured for Backblaze B2 with SigV4 signing, `boto3 >= 1.36` checksum compatibility, least-privilege bucket-scoped keys, filename sanitization, and short-lived **presigned download URLs** (`GET /api/v1/invoices/{id}`). Switching to AWS S3 requires only clearing `S3_ENDPOINT_URL` in `.env`.
* **Schema-Enforced LLM Extraction:** Uses the official `google-genai` SDK (`client.interactions.create`, `store=False`) with Pydantic JSON Schema enforcement at `temperature=0.0` and configurable `thinking_level` (`minimal`, `low`, `medium`, `high`, `xhigh`).
* **Production Resilience Safeguards:** Enforces bounded per-request HTTP timeouts via `types.HttpOptions` (in milliseconds), excludes HTTP `429` from silent SDK retry loops so quota exhaustion fails fast instead of stalling on long `Retry-After` headers, applies bounded backoff for transient `408`/`5xx` responses, and maps failures cleanly to HTTP `429` (rate limit), `504` (timeout), and `502` (upstream error).
* **Deterministic Guardrails + Automated Retry:** Validates line-item arithmetic (`qty * unit_price == line_total`), subtotal consistency (`sum(line_items) == subtotal`), tax/total consistency (`subtotal + tax == total`), ISO 4217 currency codes, and real calendar dates using exact Python `Decimal` math (`±0.02` rounding tolerance). Failed extractions trigger 1 automated retry passing the exact validation errors back to the model.
* **Production Database Layer:** SQLAlchemy 2.0 ORM with `Numeric(14, 2)` financial columns, PostgreSQL `JSONB` audit payloads, cascading `invoice_line_items` relationships, and versioned Alembic migrations.
* **Offline Test Suite & Batch Evaluation Harness:** 21 `pytest` unit/API tests (fully mocked, zero external API calls) plus `scripts/run_eval.py` for repeatable benchmarking with `--model`, `--thinking-level`, `--timeout-sec`, and `--stop-on-rate-limit` controls.

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/extract` | Upload a PDF invoice (≤10 MB); runs full S3 + PyMuPDF + Gemini + Validator + PostgreSQL pipeline. Returns `201`, or maps errors to `400`, `413`, `422`, `429`, `502`, or `504`. |
| `GET` | `/api/v1/invoices` | Paginated list of processed invoices (`limit`, `offset`, optional `validation_status` filter). |
| `GET` | `/api/v1/invoices/{id}` | Full invoice record with line items and a fresh time-limited S3/B2 presigned PDF download URL. |
| `GET` | `/health` | Live readiness check verifying PostgreSQL (`SELECT 1`) and object storage (`HeadBucket`). |

---

## Evaluation Benchmark (`scripts/run_eval.py`)

Evaluated across **18 synthetic PDFs** (`scripts/generate_sample_invoices.py`):
* **15 valid invoices** spanning USD, EUR, INR, and GBP, varied date formats, zero-tax invoices, fractional quantities, and a 2-page enterprise invoice.
* **3 intentionally flawed source invoices** containing printed math errors (subtotal typo, total typo, and line-item arithmetic error) to test validator detection.

### Production Default Performance (`gemini-3.5-flash-lite`, `thinking_level=minimal`)

| Metric | Result |
| :--- | :--- |
| **JSON Schema Pass Rate** (all 18 PDFs) | **100.0%** (18/18) |
| **First-Pass Validation Rate** (15 valid PDFs) | **100.0%** (15/15) |
| **Post-Retry Validation Rate** (15 valid PDFs) | **100.0%** (15/15) |
| **Ground-Truth Exact Field Match** (15 valid PDFs) | **100.0%** (15/15) |
| **Flawed Source Invoice Detection** (3 broken PDFs) | **66.67%** (2/3) |
| **Median Latency (p50)** | **2,830 ms** (1,973 ms valid-only) |
| **Tail Latency (p95, burst free-tier RPM backoff)** | **93,713 ms** |

### Model & Thinking-Level Comparison

Accuracy is reported on completed API responses alongside observed free-tier capacity and December 2026 standard paid-tier pricing.

| Configuration | Completed Calls | Valid Exact Match (Completed) | Flawed Source Detection (Completed) | Median Latency (p50) | Paid API Pricing (per 1M tokens) | Observed Free-Tier Limits |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`gemini-3.5-flash-lite` (`minimal`, default)** | **18 / 18** | **100.0%** (15/15) | **66.7%** (2/3) | **2.83s** (1.97s valid-only) | **$0.30 in / $2.50 out** | 15 RPM / 250K TPM / 500 RPD |
| `gemini-3.5-flash-lite` (`high`, 45s timeout) | 12 / 18 *(6× load errors)* | **100.0%** (11/11) | **0.0%** (0/1 — silently fixed `inv_17`) | 3.30s | $0.30 in / $2.50 out | 15 RPM / 250K TPM / 500 RPD |
| `gemini-helium` (`high`, default) | 15 / 18 *(hit 20 RPD cap)* | **100.0%** (15/15) | Incomplete (quota cap) | 56.43s | $1.50 in / $7.50 out | 5 RPM / 250K TPM / 20 RPD |
| `gemini-helium` (`minimal`, 45s timeout) | 3 / 18 *(5× 503, 10× timeout)* | **100.0%** (2/2) | **100.0%** (1/1 — `inv_18`) | 45.09s *(timeout-bound)* | $1.50 in / $7.50 out | 5 RPM / 250K TPM / 20 RPD |

### Architecture & Evaluation Takeaways

* **Production Default Justification (`gemini-3.5-flash-lite` + `minimal`):** Matched `gemini-helium` at **100% exact match** across all 15 valid invoices while running **~20–28× faster**, costing **5× less on input / 3× less on output**, and providing **25× higher free-tier daily headroom** (`500` vs. `20` RPD).
* **Why `minimal` Thinking Beats `high` for Extraction:** Raising `thinking_level` to `high` on `gemini-3.5-flash-lite` increased latency and caused the model to spend 16.2s silently recalculating and "fixing" a printed total typo (`inv_17`) on pass 0 (`status=passed`, `exact=False`), masking a real source billing error. Keeping `minimal` thinking preserves literal transcription fidelity so the deterministic Python validator reliably catches source discrepancies.
* **Faithfulness vs. Self-Correction on Retry:** On 2 of the 3 broken source PDFs (`inv_17`, `inv_18`), `gemini-3.5-flash-lite (minimal)` faithfully preserved the printed errors and the validator flagged them as `failed`. On `inv_16` (subtotal typo), it extracted the typo on pass 0, then recalculated the subtotal on retry to satisfy the validator (`passed_after_retry`, `exact=False`). Tightening the retry prompt to fix only *extraction* mistakes—without overriding figures printed on the source document—is a straightforward v2 improvement.
* **Resilience Safeguards Verified Under Load:** Bounded `HttpOptions` timeouts, `429` fail-fast handling, and `--stop-on-rate-limit` prevented indefinite SDK stalls during transient `503` high-demand spikes and saved diagnostic error payloads cleanly to `eval_results/`.

---

## Tech Stack

* **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`
* **LLM & PDF:** `google-genai` (Gemini API), PyMuPDF (`pymupdf`)
* **Database:** PostgreSQL 18 (Docker), SQLAlchemy 2.0, `psycopg` v3, Alembic
* **Cloud Storage:** Backblaze B2 (S3-Compatible API) via `boto3`
* **Quality & Testing:** `pytest`, `httpx`, `ruff`

---

## Local Setup & Quickstart

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
# Fill in POSTGRES_PASSWORD, S3_* (Backblaze B2 or AWS S3), and GEMINI_API_KEY
# Optional safeguards: GEMINI_REQUEST_TIMEOUT_SEC, GEMINI_HTTP_RETRY_ATTEMPTS, GEMINI_THINKING_LEVEL
```

### 2. Install Dependencies (Virtual Environment)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Start PostgreSQL & Run Migrations
```powershell
docker compose up -d
alembic upgrade head
```

### 4. Launch the API
```powershell
uvicorn app.main:app --reload
```
Open interactive Swagger docs at `http://127.0.0.1:8000/docs`.

### 5. Run Tests, Linter & Batch Evaluation
```powershell
pytest
ruff check .

# Generate 18 synthetic test PDFs + ground truth and run benchmark
python scripts/generate_sample_invoices.py
python scripts/run_eval.py

# Optional: override model, thinking level, timeout, or inter-request delay
python scripts/run_eval.py --model gemini-3.5-flash-lite --thinking-level minimal --timeout-sec 45 --delay-sec 1
```

---

## Project Structure

```text
doc-extraction-api/
├── alembic/                 # Database migrations
├── app/
│   ├── api/v1/              # FastAPI routes (/extract, /invoices, /health)
│   ├── core/                # Typed Pydantic settings & structured logging
│   ├── db/                  # SQLAlchemy 2.0 session, ORM models, repository
│   ├── schemas/             # Pydantic extraction & API response schemas
│   ├── services/            # S3/B2 storage, PyMuPDF parser, Gemini extractor, validator, pipeline
│   └── main.py              # FastAPI app factory
├── scripts/
│   ├── generate_sample_invoices.py
│   └── run_eval.py
├── tests/                   # 21 offline pytest unit & FastAPI endpoint tests
├── docker-compose.yml
├── pyproject.toml
├── requirements.txt
└── .env.example
```