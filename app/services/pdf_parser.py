import pymupdf


class PDFParseError(RuntimeError):
    """Raised when uploaded bytes cannot be parsed as a readable PDF."""


class EmptyPDFError(PDFParseError):
    """Raised when a PDF contains no extractable text (e.g., scanned image-only PDF)."""


def extract_text_from_pdf_bytes(
    pdf_bytes: bytes,
    *,
    max_pages: int = 25,
) -> str:
    if not pdf_bytes:
        raise PDFParseError("Uploaded file is empty.")

    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            if doc.is_encrypted:
                raise PDFParseError("Password-protected PDFs are not supported.")

            if doc.page_count == 0:
                raise EmptyPDFError("PDF contains zero pages.")

            if doc.page_count > max_pages:
                raise PDFParseError(
                    f"PDF has {doc.page_count} pages, exceeding the limit of {max_pages}."
                )

            pages: list[str] = []
            for idx, page in enumerate(doc, start=1):
                page_text = page.get_text("text", sort=True).strip()
                if page_text:
                    pages.append(f"--- Page {idx} ---\n{page_text}")
    except PDFParseError:
        raise
    except Exception as exc:
        raise PDFParseError(f"Invalid or corrupted PDF file: {exc}") from exc

    full_text = "\n\n".join(pages).strip()
    if not full_text:
        raise EmptyPDFError(
            "No extractable text found in PDF. Scanned image-only PDFs require OCR."
        )

    return full_text
