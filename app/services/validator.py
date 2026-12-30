from datetime import date as DateType
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.schemas.invoice import ExtractedInvoice, ValidationResult

TWO_PLACES = Decimal("0.01")


def to_decimal(value: float | int | str | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None


def validate_invoice(
    invoice: ExtractedInvoice,
    *,
    tolerance: Decimal = Decimal("0.02"),
) -> ValidationResult:
    errors: list[str] = []
    parsed_date: DateType | None = None

    # 1. Core metadata presence
    if not invoice.vendor or not invoice.vendor.strip():
        errors.append("Missing required field: vendor.")

    if not invoice.invoice_number or not invoice.invoice_number.strip():
        errors.append("Missing required field: invoice_number.")

    if not invoice.currency or len(invoice.currency.strip()) != 3:
        errors.append(
            f"Invalid currency '{invoice.currency}': expected a 3-letter ISO 4217 code (e.g., USD)."
        )

    # 2. Strict ISO date validation
    if not invoice.date or not invoice.date.strip():
        errors.append("Missing required field: date (expected YYYY-MM-DD).")
    else:
        raw_date = invoice.date.strip()
        try:
            candidate = DateType.fromisoformat(raw_date)
            if not (1990 <= candidate.year <= 2035):
                errors.append(
                    f"Invoice date '{raw_date}' is outside the valid year range (1990-2035)."
                )
            else:
                parsed_date = candidate
        except ValueError:
            errors.append(
                f"Invalid invoice date '{raw_date}': "
                "must be a real calendar date in YYYY-MM-DD format."
            )

    # 3. Line-item validation & sum check
    if not invoice.line_items:
        errors.append("No line_items extracted; expected at least one line item.")

    line_sum = Decimal("0.00")
    for idx, item in enumerate(invoice.line_items, start=1):
        item_total = to_decimal(item.line_total)
        if item_total is None:
            errors.append(f"Line item #{idx} ('{item.description}') has invalid line_total.")
            continue

        line_sum += item_total

        if item.quantity is not None and item.unit_price is not None:
            try:
                qty = Decimal(str(item.quantity))
                unit = Decimal(str(item.unit_price))
                expected_line_total = (qty * unit).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
                if abs(expected_line_total - item_total) > tolerance:
                    errors.append(
                        f"Line item #{idx} ('{item.description}') math mismatch: "
                        f"quantity ({qty}) * unit_price ({unit}) = {expected_line_total}, "
                        f"but extracted line_total is {item_total}."
                    )
            except (InvalidOperation, ValueError):
                errors.append(
                    f"Line item #{idx} ('{item.description}') has invalid quantity or unit_price."
                )

    # 4. Subtotal, tax, and total checks
    subtotal = to_decimal(invoice.subtotal)
    tax = to_decimal(invoice.tax_amount)
    total = to_decimal(invoice.total_amount)

    if subtotal is None:
        errors.append("Missing required field: subtotal.")
    elif invoice.line_items and abs(line_sum - subtotal) > tolerance:
        errors.append(
            f"Line items sum ({line_sum}) does not equal subtotal ({subtotal}). "
            f"Difference: {abs(line_sum - subtotal)}."
        )

    if tax is not None and tax < Decimal("0.00"):
        errors.append(f"tax_amount ({tax}) cannot be negative.")

    if total is None:
        errors.append("Missing required field: total_amount.")
    elif total < Decimal("0.00"):
        errors.append(f"total_amount ({total}) cannot be negative.")

    if subtotal is not None and total is not None:
        effective_tax = tax if tax is not None else Decimal("0.00")
        expected_total = (subtotal + effective_tax).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        if abs(expected_total - total) > tolerance:
            errors.append(
                f"Subtotal ({subtotal}) + tax_amount ({effective_tax}) = {expected_total}, "
                f"which does not equal total_amount ({total})."
            )

    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        parsed_date=parsed_date,
    )
