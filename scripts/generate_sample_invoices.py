import json
from pathlib import Path

import pymupdf

OUTPUT_DIR = Path("sample_data/eval")

INVOICES: list[dict] = [
    {
        "filename": "inv_01_northstar_usd.pdf",
        "expect_validation_pass": True,
        "date_display": "2026-12-20",
        "currency_symbol": "$",
        "tax_label": "Tax (8%)",
        "ground_truth": {
            "vendor": "Northstar Analytics LLC",
            "invoice_number": "NS-2026-1042",
            "date": "2026-12-20",
            "currency": "USD",
            "line_items": [
                {
                    "description": "Data Warehouse Architecture",
                    "quantity": 4,
                    "unit_price": 250.0,
                    "line_total": 1000.0,
                },
                {
                    "description": "BI Dashboard Setup",
                    "quantity": 2,
                    "unit_price": 300.0,
                    "line_total": 600.0,
                },
            ],
            "subtotal": 1600.0,
            "tax_amount": 128.0,
            "total_amount": 1728.0,
        },
    },
    {
        "filename": "inv_02_acme_cloud_usd.pdf",
        "expect_validation_pass": True,
        "date_display": "December 18, 2026",
        "currency_symbol": "$",
        "tax_label": "Sales Tax (10%)",
        "ground_truth": {
            "vendor": "Acme Cloud Solutions Inc.",
            "invoice_number": "AC-2026-0419",
            "date": "2026-12-18",
            "currency": "USD",
            "line_items": [
                {
                    "description": "API Infrastructure Setup",
                    "quantity": 2,
                    "unit_price": 450.0,
                    "line_total": 900.0,
                },
                {
                    "description": "Managed Database Hosting",
                    "quantity": 1,
                    "unit_price": 150.0,
                    "line_total": 150.0,
                },
            ],
            "subtotal": 1050.0,
            "tax_amount": 105.0,
            "total_amount": 1155.0,
        },
    },
    {
        "filename": "inv_03_bharat_tech_inr.pdf",
        "expect_validation_pass": True,
        "date_display": "14 Nov 2026",
        "currency_symbol": "INR ",
        "tax_label": "GST (18%)",
        "ground_truth": {
            "vendor": "Bharat Data Systems Pvt Ltd",
            "invoice_number": "BDS/26-27/088",
            "date": "2026-11-14",
            "currency": "INR",
            "line_items": [
                {
                    "description": "ETL Pipeline Development",
                    "quantity": 10,
                    "unit_price": 2500.0,
                    "line_total": 25000.0,
                },
                {
                    "description": "Cloud Security Audit",
                    "quantity": 1,
                    "unit_price": 15000.0,
                    "line_total": 15000.0,
                },
            ],
            "subtotal": 40000.0,
            "tax_amount": 7200.0,
            "total_amount": 47200.0,
        },
    },
    {
        "filename": "inv_04_berlin_design_eur.pdf",
        "expect_validation_pass": True,
        "date_display": "03 Oct 2026",
        "currency_symbol": "EUR ",
        "tax_label": "VAT (19%)",
        "ground_truth": {
            "vendor": "Klara Digital Studio GmbH",
            "invoice_number": "KDS-2026-771",
            "date": "2026-10-03",
            "currency": "EUR",
            "line_items": [
                {
                    "description": "UX Wireframe Sprint",
                    "quantity": 3,
                    "unit_price": 400.0,
                    "line_total": 1200.0,
                },
                {
                    "description": "Design System Tokens",
                    "quantity": 2,
                    "unit_price": 350.0,
                    "line_total": 700.0,
                },
                {
                    "description": "Accessibility Review",
                    "quantity": 1,
                    "unit_price": 300.0,
                    "line_total": 300.0,
                },
            ],
            "subtotal": 2200.0,
            "tax_amount": 418.0,
            "total_amount": 2618.0,
        },
    },
    {
        "filename": "inv_05_london_legal_gbp.pdf",
        "expect_validation_pass": True,
        "date_display": "2026-09-22",
        "currency_symbol": "GBP ",
        "tax_label": "VAT (20%)",
        "ground_truth": {
            "vendor": "Thames Advisory LLP",
            "invoice_number": "TA-90451",
            "date": "2026-09-22",
            "currency": "GBP",
            "line_items": [
                {
                    "description": "Contract Redline Review",
                    "quantity": 2.5,
                    "unit_price": 240.0,
                    "line_total": 600.0,
                },
                {
                    "description": "Privacy Policy Drafting",
                    "quantity": 1,
                    "unit_price": 450.0,
                    "line_total": 450.0,
                },
            ],
            "subtotal": 1050.0,
            "tax_amount": 210.0,
            "total_amount": 1260.0,
        },
    },
    {
        "filename": "inv_06_zero_tax_consulting.pdf",
        "expect_validation_pass": True,
        "date_display": "August 05, 2026",
        "currency_symbol": "$",
        "tax_label": "Tax (0% - Export Exempt)",
        "ground_truth": {
            "vendor": "Summit ML Consulting",
            "invoice_number": "SML-2026-112",
            "date": "2026-08-05",
            "currency": "USD",
            "line_items": [
                {
                    "description": "Prompt Evaluation Harness",
                    "quantity": 8,
                    "unit_price": 125.0,
                    "line_total": 1000.0,
                },
                {
                    "description": "Latency Profiling Workshop",
                    "quantity": 4,
                    "unit_price": 125.0,
                    "line_total": 500.0,
                },
            ],
            "subtotal": 1500.0,
            "tax_amount": 0.0,
            "total_amount": 1500.0,
        },
    },
    {
        "filename": "inv_07_fractional_hours.pdf",
        "expect_validation_pass": True,
        "date_display": "2026-10-29",
        "currency_symbol": "$",
        "tax_label": "Tax (5%)",
        "ground_truth": {
            "vendor": "Redwood DevOps Partners",
            "invoice_number": "RDP-4409",
            "date": "2026-10-29",
            "currency": "USD",
            "line_items": [
                {
                    "description": "Docker Container Hardening",
                    "quantity": 3.5,
                    "unit_price": 120.0,
                    "line_total": 420.0,
                },
                {
                    "description": "CI/CD Pipeline Migration",
                    "quantity": 4.5,
                    "unit_price": 120.0,
                    "line_total": 540.0,
                },
                {
                    "description": "On-Call Runbook Review",
                    "quantity": 1,
                    "unit_price": 240.0,
                    "line_total": 240.0,
                },
            ],
            "subtotal": 1200.0,
            "tax_amount": 60.0,
            "total_amount": 1260.0,
        },
    },
    {
        "filename": "inv_08_single_item_saas.pdf",
        "expect_validation_pass": True,
        "date_display": "July 01, 2026",
        "currency_symbol": "$",
        "tax_label": "Tax (7%)",
        "ground_truth": {
            "vendor": "VectorDB Cloud Inc.",
            "invoice_number": "VDB-78210",
            "date": "2026-07-01",
            "currency": "USD",
            "line_items": [
                {
                    "description": "Annual Pro Cluster License",
                    "quantity": 1,
                    "unit_price": 2400.0,
                    "line_total": 2400.0,
                },
            ],
            "subtotal": 2400.0,
            "tax_amount": 168.0,
            "total_amount": 2568.0,
        },
    },
    {
        "filename": "inv_09_hardware_order.pdf",
        "expect_validation_pass": True,
        "date_display": "2026-06-15",
        "currency_symbol": "$",
        "tax_label": "Sales Tax (6%)",
        "ground_truth": {
            "vendor": "Silicon Edge Hardware",
            "invoice_number": "SEH-33108",
            "date": "2026-06-15",
            "currency": "USD",
            "line_items": [
                {
                    "description": "NVMe SSD 2TB Drive",
                    "quantity": 5,
                    "unit_price": 160.0,
                    "line_total": 800.0,
                },
                {
                    "description": "USB-C Docking Station",
                    "quantity": 3,
                    "unit_price": 110.0,
                    "line_total": 330.0,
                },
                {
                    "description": "27-inch 4K Monitor",
                    "quantity": 2,
                    "unit_price": 435.0,
                    "line_total": 870.0,
                },
            ],
            "subtotal": 2000.0,
            "tax_amount": 120.0,
            "total_amount": 2120.0,
        },
    },
    {
        "filename": "inv_10_bengaluru_cloud_inr.pdf",
        "expect_validation_pass": True,
        "date_display": "2026-12-01",
        "currency_symbol": "INR ",
        "tax_label": "IGST (18%)",
        "ground_truth": {
            "vendor": "Indus Compute Labs Pvt Ltd",
            "invoice_number": "ICL-2026-509",
            "date": "2026-12-01",
            "currency": "INR",
            "line_items": [
                {
                    "description": "GPU Inference Node Hours",
                    "quantity": 40,
                    "unit_price": 350.0,
                    "line_total": 14000.0,
                },
                {
                    "description": "Object Storage Tier",
                    "quantity": 1,
                    "unit_price": 2000.0,
                    "line_total": 2000.0,
                },
                {
                    "description": "Dedicated Support Plan",
                    "quantity": 1,
                    "unit_price": 4000.0,
                    "line_total": 4000.0,
                },
            ],
            "subtotal": 20000.0,
            "tax_amount": 3600.0,
            "total_amount": 23600.0,
        },
    },
    {
        "filename": "inv_11_five_lines_marketing.pdf",
        "expect_validation_pass": True,
        "date_display": "November 28, 2026",
        "currency_symbol": "$",
        "tax_label": "Tax (8.5%)",
        "ground_truth": {
            "vendor": "Beacon Growth Agency",
            "invoice_number": "BGA-2026-1904",
            "date": "2026-11-28",
            "currency": "USD",
            "line_items": [
                {
                    "description": "SEO Technical Audit",
                    "quantity": 1,
                    "unit_price": 800.0,
                    "line_total": 800.0,
                },
                {
                    "description": "Landing Page Copywriting",
                    "quantity": 4,
                    "unit_price": 200.0,
                    "line_total": 800.0,
                },
                {
                    "description": "Paid Search Setup",
                    "quantity": 1,
                    "unit_price": 600.0,
                    "line_total": 600.0,
                },
                {
                    "description": "Analytics Tagging",
                    "quantity": 2,
                    "unit_price": 150.0,
                    "line_total": 300.0,
                },
                {
                    "description": "Monthly Performance Report",
                    "quantity": 1,
                    "unit_price": 500.0,
                    "line_total": 500.0,
                },
            ],
            "subtotal": 3000.0,
            "tax_amount": 255.0,
            "total_amount": 3255.0,
        },
    },
    {
        "filename": "inv_12_paris_ai_eur.pdf",
        "expect_validation_pass": True,
        "date_display": "19 Oct 2026",
        "currency_symbol": "EUR ",
        "tax_label": "TVA (20%)",
        "ground_truth": {
            "vendor": "Lumiere AI Services SAS",
            "invoice_number": "LAS-2026-064",
            "date": "2026-10-19",
            "currency": "EUR",
            "line_items": [
                {
                    "description": "RAG Retrieval Tuning",
                    "quantity": 5,
                    "unit_price": 520.0,
                    "line_total": 2600.0,
                },
                {
                    "description": "Document Chunking Benchmark",
                    "quantity": 2,
                    "unit_price": 450.0,
                    "line_total": 900.0,
                },
            ],
            "subtotal": 3500.0,
            "tax_amount": 700.0,
            "total_amount": 4200.0,
        },
    },
    {
        "filename": "inv_13_small_cents_usd.pdf",
        "expect_validation_pass": True,
        "date_display": "2026-12-09",
        "currency_symbol": "$",
        "tax_label": "Tax (10%)",
        "ground_truth": {
            "vendor": "Metro Office Supplies Co",
            "invoice_number": "MOS-88412",
            "date": "2026-12-09",
            "currency": "USD",
            "line_items": [
                {
                    "description": "A4 Printer Paper Reams",
                    "quantity": 6,
                    "unit_price": 8.50,
                    "line_total": 51.00,
                },
                {
                    "description": "Whiteboard Marker Pack",
                    "quantity": 4,
                    "unit_price": 12.25,
                    "line_total": 49.00,
                },
                {
                    "description": "Ergonomic Wrist Rest",
                    "quantity": 2,
                    "unit_price": 19.75,
                    "line_total": 39.50,
                },
            ],
            "subtotal": 139.50,
            "tax_amount": 13.95,
            "total_amount": 153.45,
        },
    },
    {
        "filename": "inv_14_multipage_enterprise.pdf",
        "expect_validation_pass": True,
        "multipage": True,
        "date_display": "2026-12-12",
        "currency_symbol": "$",
        "tax_label": "Tax (10%)",
        "ground_truth": {
            "vendor": "Vanguard Enterprise Systems",
            "invoice_number": "VES-2026-9901",
            "date": "2026-12-12",
            "currency": "USD",
            "line_items": [
                {
                    "description": "Phase 1 Architecture Blueprint",
                    "quantity": 1,
                    "unit_price": 3200.0,
                    "line_total": 3200.0,
                },
                {
                    "description": "PostgreSQL Migration Service",
                    "quantity": 1,
                    "unit_price": 1800.0,
                    "line_total": 1800.0,
                },
                {
                    "description": "Load Testing Suite",
                    "quantity": 2,
                    "unit_price": 750.0,
                    "line_total": 1500.0,
                },
                {
                    "description": "Production Cutover Support",
                    "quantity": 5,
                    "unit_price": 300.0,
                    "line_total": 1500.0,
                },
            ],
            "subtotal": 8000.0,
            "tax_amount": 800.0,
            "total_amount": 8800.0,
        },
    },
    {
        "filename": "inv_15_zero_tax_freelance.pdf",
        "expect_validation_pass": True,
        "date_display": "December 27, 2026",
        "currency_symbol": "GBP ",
        "tax_label": "VAT (0%)",
        "ground_truth": {
            "vendor": "Clara Brooks Freelance Engineering",
            "invoice_number": "CB-2026-031",
            "date": "2026-12-27",
            "currency": "GBP",
            "line_items": [
                {
                    "description": "FastAPI Backend Refactor",
                    "quantity": 6,
                    "unit_price": 95.0,
                    "line_total": 570.0,
                },
                {
                    "description": "Pytest Coverage Expansion",
                    "quantity": 4,
                    "unit_price": 95.0,
                    "line_total": 380.0,
                },
            ],
            "subtotal": 950.0,
            "tax_amount": 0.0,
            "total_amount": 950.0,
        },
    },
    # --- 3 Intentionally Flawed Source Invoices (should be caught by validator) ---
    {
        "filename": "inv_16_flawed_subtotal_typo.pdf",
        "expect_validation_pass": False,
        "date_display": "2026-12-10",
        "currency_symbol": "$",
        "tax_label": "Tax (10%)",
        "ground_truth": {
            "vendor": "Faulty Billing Corp",
            "invoice_number": "FBC-ERR-01",
            "date": "2026-12-10",
            "currency": "USD",
            "line_items": [
                {
                    "description": "Server Setup",
                    "quantity": 2,
                    "unit_price": 300.0,
                    "line_total": 600.0,
                },
                {
                    "description": "Monitoring Setup",
                    "quantity": 1,
                    "unit_price": 200.0,
                    "line_total": 200.0,
                },
            ],
            "subtotal": 950.0,  # Intentionally wrong (true sum = 800.0)
            "tax_amount": 95.0,
            "total_amount": 1045.0,
        },
    },
    {
        "filename": "inv_17_flawed_total_typo.pdf",
        "expect_validation_pass": False,
        "date_display": "2026-12-11",
        "currency_symbol": "$",
        "tax_label": "Tax (10%)",
        "ground_truth": {
            "vendor": "Broken Total Solutions",
            "invoice_number": "BTS-ERR-02",
            "date": "2026-12-11",
            "currency": "USD",
            "line_items": [
                {
                    "description": "Data Labeling Batch",
                    "quantity": 5,
                    "unit_price": 100.0,
                    "line_total": 500.0,
                },
            ],
            "subtotal": 500.0,
            "tax_amount": 50.0,
            "total_amount": 610.0,  # Intentionally wrong (500 + 50 = 550)
        },
    },
    {
        "filename": "inv_18_flawed_line_math.pdf",
        "expect_validation_pass": False,
        "date_display": "2026-12-14",
        "currency_symbol": "$",
        "tax_label": "Tax (0%)",
        "ground_truth": {
            "vendor": "Mismatch Line Items LLC",
            "invoice_number": "MLI-ERR-03",
            "date": "2026-12-14",
            "currency": "USD",
            "line_items": [
                {
                    "description": "Security Review",
                    "quantity": 4,
                    "unit_price": 150.0,
                    "line_total": 750.0,
                },  # 4*150=600
            ],
            "subtotal": 750.0,
            "tax_amount": 0.0,
            "total_amount": 750.0,
        },
    },
]


def _format_money(symbol: str, value: float) -> str:
    return f"{symbol}{value:,.2f}"


def _render_pdf(spec: dict, path: Path) -> None:
    gt = spec["ground_truth"]
    sym = spec["currency_symbol"]
    doc = pymupdf.open()

    header_lines = [
        f"INVOICE - {gt['vendor'].upper()}",
        "=" * 68,
        f"Vendor:         {gt['vendor']}",
        f"Invoice Number: {gt['invoice_number']}",
        f"Invoice Date:   {spec['date_display']}",
        f"Currency:       {gt['currency']}",
        "",
        f"{'Description':<34} {'Qty':>6} {'Unit Price':>12} {'Line Total':>13}",
        "-" * 68,
    ]

    item_lines = [
        f"{item['description']:<34} {item['quantity']:>6g} "
        f"{_format_money(sym, item['unit_price']):>12} "
        f"{_format_money(sym, item['line_total']):>13}"
        for item in gt["line_items"]
    ]

    footer_lines = [
        "-" * 68,
        f"{'Subtotal:':<54} {_format_money(sym, gt['subtotal']):>13}",
        f"{spec['tax_label'] + ':':<54} {_format_money(sym, gt['tax_amount']):>13}",
        f"{'Total Amount Due:':<54} {_format_money(sym, gt['total_amount']):>13}",
    ]

    if spec.get("multipage"):
        p1 = doc.new_page()
        p1.insert_text(
            (45, 55),
            "\n".join(header_lines + item_lines[:2] + ["", "(Continued on page 2)"]),
            fontname="cour",
            fontsize=9.5,
        )
        p2 = doc.new_page()
        p2.insert_text(
            (45, 55),
            "\n".join(
                [
                    f"Invoice {gt['invoice_number']} (Page 2)",
                    "-" * 68,
                    *item_lines[2:],
                    *footer_lines,
                ]
            ),
            fontname="cour",
            fontsize=9.5,
        )
    else:
        p1 = doc.new_page()
        p1.insert_text(
            (45, 55),
            "\n".join(header_lines + item_lines + footer_lines),
            fontname="cour",
            fontsize=9.5,
        )

    doc.save(path)
    doc.close()


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    for spec in INVOICES:
        pdf_path = OUTPUT_DIR / spec["filename"]
        _render_pdf(spec, pdf_path)
        manifest.append(
            {
                "filename": spec["filename"],
                "expect_validation_pass": spec["expect_validation_pass"],
                "ground_truth": spec["ground_truth"],
            }
        )

    gt_path = OUTPUT_DIR / "ground_truth.json"
    gt_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Generated {len(manifest)} invoice PDFs and {gt_path}")


if __name__ == "__main__":
    main()
