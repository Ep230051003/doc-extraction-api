import argparse
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import get_settings  # noqa: E402
from app.services.llm_extractor import (  # noqa: E402
    ExtractionError,
    LLMInvoiceExtractor,
    RateLimitExtractionError,
)
from app.services.pdf_parser import extract_text_from_pdf_bytes  # noqa: E402
from app.services.validator import to_decimal  # noqa: E402

DEFAULT_EVAL_DIR = Path("sample_data/eval")
RESULTS_DIR = Path("eval_results")


def _norm_str(val: str | None) -> str:
    return " ".join((val or "").strip().lower().split())


def _dec_close(a: float | None, b: float | None, tol: Decimal = Decimal("0.02")) -> bool:
    da, db = to_decimal(a), to_decimal(b)
    if da is None or db is None:
        return da == db
    return abs(da - db) <= tol


def _score_against_ground_truth(extracted: dict, gt: dict) -> dict[str, bool]:
    return {
        "vendor": _norm_str(extracted.get("vendor")) == _norm_str(gt["vendor"]),
        "invoice_number": _norm_str(extracted.get("invoice_number"))
        == _norm_str(gt["invoice_number"]),
        "date": (extracted.get("date") or "").strip() == gt["date"],
        "currency": _norm_str(extracted.get("currency")) == _norm_str(gt["currency"]),
        "subtotal": _dec_close(extracted.get("subtotal"), gt["subtotal"]),
        "tax_amount": _dec_close(extracted.get("tax_amount"), gt["tax_amount"]),
        "total_amount": _dec_close(extracted.get("total_amount"), gt["total_amount"]),
        "line_items_count": len(extracted.get("line_items", [])) == len(gt["line_items"]),
    }


def _percentile(values: list[int], pct: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch invoice extraction evaluator.")
    parser.add_argument("--eval-dir", type=Path, default=DEFAULT_EVAL_DIR)
    parser.add_argument("--model", type=str, default=None, help="Override GEMINI_MODEL from .env")
    parser.add_argument(
        "--thinking-level",
        type=str,
        default=None,
        choices=["minimal", "low", "medium", "high", "xhigh"],
        help="Optional reasoning level (e.g., minimal or low for gemini-helium).",
    )
    parser.add_argument(
        "--timeout-sec",
        type=float,
        default=45.0,
        help="Per-request HTTP timeout in seconds (sent as ms in HttpOptions).",
    )
    parser.add_argument("--delay-sec", type=float, default=0.5, help="Pause between API calls")
    parser.add_argument(
        "--stop-on-rate-limit",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Stop early on HTTP 429 / quota exhaustion and save partial results.",
    )
    args = parser.parse_args()

    gt_path = args.eval_dir / "ground_truth.json"
    if not gt_path.exists():
        raise FileNotFoundError(
            f"{gt_path} not found. Run `python scripts/generate_sample_invoices.py` first."
        )

    settings = get_settings()
    if args.model:
        settings = settings.model_copy(update={"gemini_model": args.model})

    extractor = LLMInvoiceExtractor(
        settings,
        thinking_level=args.thinking_level,
        request_timeout_sec=args.timeout_sec,
    )
    dataset: list[dict] = json.loads(gt_path.read_text(encoding="utf-8"))

    print(
        f"Running evaluation on {len(dataset)} PDFs | Model: {settings.gemini_model} "
        f"| thinking={extractor.thinking_level or 'default'} "
        f"| timeout={extractor.request_timeout_sec}s"
    )
    print("-" * 78)

    records: list[dict] = []
    latencies: list[int] = []
    aborted_early = False

    for idx, entry in enumerate(dataset, start=1):
        pdf_path = args.eval_dir / entry["filename"]
        pdf_bytes = pdf_path.read_bytes()
        expect_pass = entry["expect_validation_pass"]
        gt = entry["ground_truth"]

        start = time.perf_counter()
        schema_ok = False
        validation_status = "error"
        retry_count = 0
        errors: list[str] = []
        field_scores: dict[str, bool] = {}
        hit_rate_limit = False

        try:
            text = extract_text_from_pdf_bytes(pdf_bytes)
            outcome = extractor.extract_and_validate(text)
            schema_ok = True
            validation_status = outcome.validation_status
            retry_count = outcome.retry_count
            errors = outcome.validation_errors
            field_scores = _score_against_ground_truth(outcome.extracted.model_dump(), gt)
        except RateLimitExtractionError as exc:
            validation_status = "rate_limited"
            hit_rate_limit = True
            errors = [str(exc)]
        except ExtractionError as exc:
            errors = [str(exc)]

        latency_ms = int((time.perf_counter() - start) * 1000)
        latencies.append(latency_ms)
        exact_match = bool(field_scores) and all(field_scores.values())

        print(
            f"[{idx:02d}/{len(dataset):02d}] {entry['filename']:<33} | "
            f"status={validation_status:<18} | retries={retry_count} | "
            f"exact={str(exact_match):<5} | {latency_ms}ms"
        )

        records.append(
            {
                "filename": entry["filename"],
                "expect_validation_pass": expect_pass,
                "schema_ok": schema_ok,
                "validation_status": validation_status,
                "retry_count": retry_count,
                "latency_ms": latency_ms,
                "exact_match": exact_match,
                "field_scores": field_scores,
                "validation_errors": errors,
            }
        )

        if hit_rate_limit and args.stop_on_rate_limit:
            aborted_early = True
            print("Rate limit / quota error detected — stopping early and saving partial report.")
            break

        if idx < len(dataset) and args.delay_sec > 0:
            time.sleep(args.delay_sec)

    # Aggregate metrics over attempted records
    total_n = len(records)
    valid_set = [r for r in records if r["expect_validation_pass"]]
    flawed_set = [r for r in records if not r["expect_validation_pass"]]

    schema_pass_rate = sum(r["schema_ok"] for r in records) / total_n * 100 if total_n else 0.0
    first_pass_rate = (
        sum(r["validation_status"] == "passed" for r in valid_set) / len(valid_set) * 100
        if valid_set
        else 0.0
    )
    post_retry_pass_rate = (
        sum(r["validation_status"] in {"passed", "passed_after_retry"} for r in valid_set)
        / len(valid_set)
        * 100
        if valid_set
        else 0.0
    )
    exact_match_rate = (
        sum(r["exact_match"] for r in valid_set) / len(valid_set) * 100 if valid_set else 0.0
    )
    flawed_caught_rate = (
        sum(r["validation_status"] == "failed" for r in flawed_set) / len(flawed_set) * 100
        if flawed_set
        else 0.0
    )

    summary = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "model": settings.gemini_model,
        "thinking_level": extractor.thinking_level or "default",
        "timeout_sec": extractor.request_timeout_sec,
        "planned_pdfs": len(dataset),
        "attempted_pdfs": total_n,
        "aborted_early": aborted_early,
        "valid_pdfs": len(valid_set),
        "flawed_pdfs": len(flawed_set),
        "schema_pass_rate_pct": round(schema_pass_rate, 2),
        "valid_first_pass_validation_pct": round(first_pass_rate, 2),
        "valid_post_retry_validation_pct": round(post_retry_pass_rate, 2),
        "valid_ground_truth_exact_match_pct": round(exact_match_rate, 2),
        "flawed_invoice_detection_pct": round(flawed_caught_rate, 2),
        "latency_ms_avg": int(statistics.mean(latencies)) if latencies else 0,
        "latency_ms_p50": _percentile(latencies, 50),
        "latency_ms_p95": _percentile(latencies, 95),
    }

    print("\n=== EVALUATION SUMMARY ===")
    for k, v in summary.items():
        print(f"  {k:<36}: {v}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    safe_model = settings.gemini_model.replace("/", "_")
    out_file = RESULTS_DIR / f"eval_{safe_model}_{stamp}.json"
    out_file.write_text(
        json.dumps({"summary": summary, "records": records}, indent=2),
        encoding="utf-8",
    )
    print(f"\nSaved full report -> {out_file}")


if __name__ == "__main__":
    main()