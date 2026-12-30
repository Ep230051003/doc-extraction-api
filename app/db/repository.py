import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Invoice, InvoiceLineItem


def create_invoice(
    db: Session,
    *,
    invoice: Invoice,
    line_items: Sequence[InvoiceLineItem],
) -> Invoice:
    invoice.line_items = list(line_items)
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


def get_invoice_by_id(db: Session, invoice_id: uuid.UUID) -> Invoice | None:
    stmt = select(Invoice).options(selectinload(Invoice.line_items)).where(Invoice.id == invoice_id)
    return db.execute(stmt).scalar_one_or_none()


def list_invoices(
    db: Session,
    *,
    limit: int = 20,
    offset: int = 0,
    validation_status: str | None = None,
) -> tuple[list[Invoice], int]:
    base_stmt = select(Invoice)
    count_stmt = select(func.count()).select_from(Invoice)

    if validation_status:
        base_stmt = base_stmt.where(Invoice.validation_status == validation_status)
        count_stmt = count_stmt.where(Invoice.validation_status == validation_status)

    total = db.execute(count_stmt).scalar_one()
    items = list(
        db.execute(base_stmt.order_by(Invoice.created_at.desc()).limit(limit).offset(offset))
        .scalars()
        .all()
    )
    return items, total
