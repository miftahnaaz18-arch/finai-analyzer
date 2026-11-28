# -*- coding: utf-8 -*-
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAMPLE_PDF_DIR = os.path.join(BASE_DIR, "sample_datasets")


def _pdf_escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_multipage_pdf(output_path, pages_lines):
    """
    Writes a clean, valid PDF 1.4 file with Helvetica text lines per page.
    Zero external dependencies; readable by pdfplumber and any PDF viewer.
    """
    objects = []  # 1-indexed via list position + 1

    # Reserve IDs: 1 = Catalog, 2 = Pages, 3 = Font
    page_obj_ids = []
    content_obj_ids = []
    next_id = 4

    for _ in pages_lines:
        page_obj_ids.append(next_id)
        content_obj_ids.append(next_id + 1)
        next_id += 2

    kids_ref = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append("<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids_ref}] /Count {len(pages_lines)} >>")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    for idx, lines in enumerate(pages_lines):
        pid = page_obj_ids[idx]
        cid = content_obj_ids[idx]

        stream_cmds = ["BT", "/F1 10 Tf", "50 750 Td", "14 TL"]
        first = True
        for raw_line in lines:
            safe = _pdf_escape(raw_line.encode("latin-1", "replace").decode("latin-1"))
            if first:
                stream_cmds.append(f"({safe}) Tj")
                first = False
            else:
                stream_cmds.append(f"T* ({safe}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>"
        )
        objects.append(
            f"<< /Length {len(stream_bytes)} >>\nstream\n{stream_bytes.decode('latin-1')}\nendstream"
        )

    pdf_parts = [b"%PDF-1.4\n"]
    offsets = [0]
    for obj_id, body in enumerate(objects, start=1):
        offsets.append(sum(len(p) for p in pdf_parts))
        pdf_parts.append(f"{obj_id} 0 obj\n{body}\nendobj\n".encode("latin-1"))

    xref_offset = sum(len(p) for p in pdf_parts)
    xref_lines = [f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"]
    for off in offsets[1:]:
        xref_lines.append(f"{off:010d} 00000 n \n")
    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    )
    pdf_parts.append("".join(xref_lines).encode("latin-1"))
    pdf_parts.append(trailer.encode("latin-1"))

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(b"".join(pdf_parts))


SAMPLE_CATALOG = {
    "novatech_fy2025_10k": {
        "doc_id": "sample_novatech_fy2025_10k",
        "filename": "NovaTech_FY2025_10K.pdf",
        "title": "NovaTech FY2025 Form 10-K",
        "category": "Financial Report",
        "doc_type": "SEC Form 10-K (Sample)",
        "currency": "USD",
        "chart_data": [
            {"year": "2023", "revenue": 4200000000.0, "net_income": 610000000.0},
            {"year": "2024", "revenue": 5150000000.0, "net_income": 845000000.0},
            {"year": "2025", "revenue": 6480000000.0, "net_income": 1190000000.0},
        ],
        "summary": (
            "NovaTech Cloud Systems Inc. reported strong FY2025 growth, with revenue rising 25.8% YoY to $6,480M "
            "and net income increasing 40.8% YoY to $1,190M ($3.71 diluted EPS). Free cash flow reached $1,390M "
            "with $2,450M in cash and marketable securities against $780M in long-term debt."
        ),
        "extracted_fields": {
            "names": ["NovaTech Cloud Systems Inc.", "North America, Europe, Asia-Pacific"],
            "dates": [
                "FY2023 - FY2025 (Reporting Periods)",
                "December 31, 2025 (Balance Sheet Date)",
                "Next 12 Months ($140M Senior Notes Maturity)",
            ],
            "amounts": [
                "Total Revenue (FY2025): $6,480M",
                "Net Income (FY2025): $1,190M",
                "Cash & Marketable Securities: $2,450M",
                "Free Cash Flow (FY2025): $1,390M",
                "Long-Term Debt: $780M ($140M current maturity)",
                "Effective Tax Rate: 19.8%",
            ],
            "clauses": [
                "CapEx & Supply Risk (Page 4): Component supply constraints may delay data center deployments.",
                "FX Exposure (Page 4): ~34% of FY2025 revenue generated outside the United States.",
                "Debt Covenant / Maturity (Page 4): $140M of senior notes mature within 12 months.",
            ],
        },
        "highlights": ["Type: SEC Form 10-K", "Pages: 4", "Gross Margin: 72.0% | FCF: $1.39B"],
        "suggested_questions": [
            "Summarize FY2023-FY2025 revenue, operating income, and net income in a table",
            "What is the Free Cash Flow, cash balance, and long-term debt maturity in FY2025?",
            "What are the key risk factors, FX exposure, and effective tax rate?",
            "What is the CEO's personal home address? (Absence Test)",
        ],
        "parsed_pages": [
            {
                "page_number": 1,
                "section_label": "Page 1",
                "table_count": 1,
                "content": """NOVATECH CLOUD SYSTEMS INC.
FORM 10-K - FISCAL YEAR 2025 ANNUAL REPORT

Item 1. Business Overview
NovaTech Cloud Systems Inc. provides enterprise AI infrastructure, observability analytics, and financial automation software across North America, Europe, and Asia-Pacific.

### Extracted Tables:
| Segment Revenue ($ Millions) | FY2023 | FY2024 | FY2025 |
| --- | --- | --- | --- |
| Cloud Platform Revenue | 2,950 | 3,780 | 4,920 |
| Enterprise Services Revenue | 1,250 | 1,370 | 1,560 |
| Total Revenue | 4,200 | 5,150 | 6,480 |
""",
            },
            {
                "page_number": 2,
                "section_label": "Page 2",
                "table_count": 1,
                "content": """Item 8. Consolidated Statements of Operations
(Amounts in millions, except per share data)

### Extracted Tables:
| Line Item ($ Millions) | FY2023 | FY2024 | FY2025 |
| --- | --- | --- | --- |
| Revenue | 4,200 | 5,150 | 6,480 |
| Cost of Revenue | 1,344 | 1,545 | 1,814 |
| Gross Profit | 2,856 | 3,605 | 4,666 |
| Operating Expenses (R&D, S&M, G&A) | 2,080 | 2,490 | 3,086 |
| Operating Income | 776 | 1,115 | 1,580 |
| Net Income | 610 | 845 | 1,190 |
| Diluted EPS ($) | 1.92 | 2.64 | 3.71 |
""",
            },
            {
                "page_number": 3,
                "section_label": "Page 3",
                "table_count": 1,
                "content": """Balance Sheet & Liquidity Highlights (As of December 31, 2025)
Cash, cash equivalents, and marketable securities totaled $2,450 million at year-end, compared to $1,890 million in FY2024. Operating cash flow reached $1,640 million and Free Cash Flow was $1,390 million after $250 million in data center capital expenditures.

### Extracted Tables:
| Balance Sheet & Cash Flow ($ Millions) | FY2024 | FY2025 |
| --- | --- | --- |
| Cash & Marketable Securities | 1,890 | 2,450 |
| Total Long-Term Debt | 920 | 780 |
| Stockholders Equity | 3,410 | 4,480 |
| Operating Cash Flow | 1,180 | 1,640 |
| Free Cash Flow (FCF) | 960 | 1,390 |
""",
            },
            {
                "page_number": 4,
                "section_label": "Page 4",
                "table_count": 0,
                "content": """Item 1A. Key Risk Factors & FY2026 Outlook
1. GPU & Cloud Capacity Headwinds: Rapid enterprise AI adoption requires ongoing data center capital expenditures; component supply constraints could delay deployment schedules.
2. Foreign Exchange Volatility: Approximately 34% of FY2025 revenue was generated outside the United States, creating currency translation exposure.
3. Competitive Pricing Pressure: Hyperscalers and specialized AI startups may pressure enterprise services margins.
4. Debt & Effective Tax Rate: Effective tax rate for FY2025 was 19.8%, and $140 million of senior notes mature within the next 12 months.
""",
            },
        ],
    },
    "novatech_fy2024_10k": {
        "doc_id": "sample_novatech_fy2024_10k",
        "filename": "NovaTech_FY2024_10K.pdf",
        "title": "NovaTech FY2024 Form 10-K",
        "category": "Financial Report (Compare Pair)",
        "doc_type": "SEC Form 10-K (Sample)",
        "currency": "USD",
        "chart_data": [
            {"year": "2022", "revenue": 3450000000.0, "net_income": 430000000.0},
            {"year": "2023", "revenue": 4200000000.0, "net_income": 610000000.0},
            {"year": "2024", "revenue": 5150000000.0, "net_income": 845000000.0},
        ],
        "summary": (
            "In FY2024, NovaTech Cloud Systems Inc. delivered $5,150M in total revenue (+22.6% YoY) and $845M in "
            "net income ($2.64 diluted EPS). Cash and marketable securities ended at $1,890M with $920M in long-term debt "
            "and $960M in free cash flow."
        ),
        "extracted_fields": {
            "names": ["NovaTech Cloud Systems Inc."],
            "dates": [
                "FY2022 - FY2024 (Reporting Periods)",
                "December 31, 2024 (Balance Sheet Date)",
            ],
            "amounts": [
                "Total Revenue (FY2024): $5,150M",
                "Net Income (FY2024): $845M",
                "Cash & Marketable Securities: $1,890M",
                "Free Cash Flow (FY2024): $960M",
                "Long-Term Debt: $920M",
                "Effective Tax Rate: 21.2%",
            ],
            "clauses": [
                "FX Exposure (Page 3): ~29% of FY2024 revenue generated outside the United States.",
                "Debt & Tax Note (Page 3): Effective tax rate was 21.2%, and $220M of credit facility matured in 2025.",
            ],
        },
        "highlights": ["Type: SEC Form 10-K (FY2024)", "Pages: 3", "Gross Margin: 70.0% | FCF: $960M"],
        "suggested_questions": [
            "What were NovaTech's FY2024 revenue, gross profit, and net income?",
            "How much cash and long-term debt did NovaTech hold at December 31, 2024?",
            "What was the FY2024 effective tax rate and international revenue share?",
            "What was the FY2026 dividend payout? (Absence Test)",
        ],
        "parsed_pages": [
            {
                "page_number": 1,
                "section_label": "Page 1",
                "table_count": 1,
                "content": """NOVATECH CLOUD SYSTEMS INC.
FORM 10-K - FISCAL YEAR 2024 ANNUAL REPORT

Item 8. Consolidated Statements of Operations (Amounts in millions)

### Extracted Tables:
| Line Item ($ Millions) | FY2022 | FY2023 | FY2024 |
| --- | --- | --- | --- |
| Revenue | 3,450 | 4,200 | 5,150 |
| Cost of Revenue | 1,104 | 1,344 | 1,545 |
| Gross Profit | 2,346 | 2,856 | 3,605 |
| Operating Income | 560 | 776 | 1,115 |
| Net Income | 430 | 610 | 845 |
| Diluted EPS ($) | 1.38 | 1.92 | 2.64 |
""",
            },
            {
                "page_number": 2,
                "section_label": "Page 2",
                "table_count": 1,
                "content": """Balance Sheet & Liquidity Summary (As of December 31, 2024)
Cash and marketable securities stood at $1,890 million against $920 million in long-term debt. Operating cash flow was $1,180 million and Free Cash Flow reached $960 million after $220 million of CapEx.
""",
            },
            {
                "page_number": 3,
                "section_label": "Page 3",
                "table_count": 0,
                "content": """Item 1A. Risk Factors & Tax Note (FY2024)
1. International Exposure: Approximately 29% of FY2024 revenue came from outside the United States.
2. Credit Facility & Tax: Effective tax rate for FY2024 was 21.2%, and $220 million under the revolving credit facility matured in 2025.
""",
            },
        ],
    },
    "apex_msa_agreement": {
        "doc_id": "sample_apex_msa_agreement",
        "filename": "Apex_Master_Services_Agreement.pdf",
        "title": "Apex SaaS Master Services Agreement",
        "category": "Legal Agreement",
        "doc_type": "Master Services Agreement",
        "currency": "USD",
        "chart_data": [],
        "summary": (
            "Master Services Agreement effective March 1, 2026 between Apex FinTech Solutions Inc. (Provider) and "
            "Meridian Capital Partners LLC (Customer) for enterprise analytics licensing worth $480,000 over 24 months. "
            "Includes a 99.95% uptime SLA, 12-month fee liability cap, 60-day termination notice, and Delaware governing law."
        ),
        "extracted_fields": {
            "names": [
                "Apex FinTech Solutions Inc. (Provider)",
                "Meridian Capital Partners LLC (Customer)",
                "Elena Vance (VP Legal, Apex)",
                "Marcus Sterling (COO, Meridian)",
            ],
            "dates": [
                "March 1, 2026 (Effective Date)",
                "February 28, 2028 (Initial 24-Month Term End)",
                "Net 30 Days (Invoice Payment Term)",
                "60 Days Prior Written Notice (Non-Renewal / Convenience)",
            ],
            "amounts": [
                "Total Contract Value: $480,000 ($240,000/year)",
                "Milestone 1 (Execution): $120,000",
                "Milestone 2 (Go-Live Acceptance): $120,000",
                "Annual Renewal Fee (Year 2): $240,000",
                "Monthly Uptime SLA: 99.95% (10% credit if <99.5%)",
                "Liability Cap: Fees paid in prior 12 months ($240,000 max)",
            ],
            "clauses": [
                "Section 4.1 Payment & Late Interest (Page 1): Net 30 payment; 1.5% monthly late fee.",
                "Section 6.2 SLA Credit Clause (Page 2): 99.95% uptime guarantee; 10% monthly service credit below 99.5%.",
                "Section 8.1 Limitation of Liability (Page 2): Capped at 12 months fees paid, excluding IP indemnity & breach of confidentiality.",
                "Section 9.3 Termination & Governing Law (Page 2): 30-day cure period for material breach; 60-day notice for non-renewal; State of Delaware law.",
            ],
        },
        "highlights": ["Type: Legal Agreement", "Pages: 2", "Contract Value: $480,000 | SLA: 99.95%"],
        "suggested_questions": [
            "Who are the parties, signatories, effective date, and total contract value?",
            "Summarize the payment milestones, SLA uptime guarantee, and service credits",
            "Explain the limitation of liability cap, termination notice, and governing law",
            "Does this agreement include a cryptocurrency escrow option? (Absence Test)",
        ],
        "parsed_pages": [
            {
                "page_number": 1,
                "section_label": "Page 1",
                "table_count": 1,
                "content": """MASTER SERVICES AGREEMENT (MSA-2026-041)
This Master Services Agreement ("Agreement") is entered into effective March 1, 2026 ("Effective Date") by and between Apex FinTech Solutions Inc. ("Provider") and Meridian Capital Partners LLC ("Customer").

Section 1. Term & Scope
Initial term is 24 months ending February 28, 2028. Provider grants Customer access to the Apex Document Intelligence Suite for up to 150 enterprise seats.

Section 4.1 Payment Schedule & Late Fees
Total 24-month contract value is $480,000 ($240,000 per year). Invoices are due Net 30 days; overdue balances accrue 1.5% interest per month.

### Extracted Tables:
| Payment Milestone | Due Trigger | Amount (USD) |
| --- | --- | --- |
| Milestone 1 - Platform Setup | Agreement Execution (March 1, 2026) | $120,000 |
| Milestone 2 - Production Go-Live | Written UAT Acceptance | $120,000 |
| Year 2 Annual Subscription | March 1, 2027 | $240,000 |
""",
            },
            {
                "page_number": 2,
                "section_label": "Page 2",
                "table_count": 0,
                "content": """Section 6.2 Service Level Agreement (SLA)
Provider guarantees 99.95% monthly platform availability. If monthly uptime falls below 99.5%, Customer receives a 10% service credit applied to the next annual invoice.

Section 8.1 Limitation of Liability
Except for intellectual property indemnification and confidentiality breaches, each party's aggregate liability is capped at total fees paid by Customer during the preceding twelve (12) months ($240,000 maximum).

Section 9.3 Termination & Governing Law
Either party may terminate for material breach if uncured within 30 days of written notice. Non-renewal requires 60 days prior written notice before February 28, 2028. Governed by the laws of the State of Delaware.

Signatures:
Provider: /s/ Elena Vance, VP Legal, Apex FinTech Solutions Inc.
Customer: /s/ Marcus Sterling, COO, Meridian Capital Partners LLC
""",
            },
        ],
    },
    "finshield_infosec_policy": {
        "doc_id": "sample_finshield_infosec_policy",
        "filename": "FinShield_InfoSec_Policy_v3.pdf",
        "title": "FinShield Information Security Policy",
        "category": "Corporate Policy",
        "doc_type": "Information Security Policy",
        "currency": "USD",
        "chart_data": [],
        "summary": (
            "FinShield Corp Information Security & Data Governance Policy (Effective January 1, 2026, Owner: CISO Office) "
            "mandates AES-256 encryption at rest, TLS 1.3 in transit, hardware MFA, 72-hour breach notification to regulators "
            "and customers, 7-year financial audit log retention, and annual SOC 2 Type II audits."
        ),
        "extracted_fields": {
            "names": [
                "FinShield Corp",
                "Priya Nair (Chief Information Security Officer)",
                "Security Incident Response Team (SIRT)",
            ],
            "dates": [
                "January 1, 2026 (Policy Effective Date)",
                "72 Hours (Regulatory & Customer Breach Notification Window)",
                "90 Days (Privileged Access Review Cycle)",
                "7 Years (Financial & Audit Log Retention)",
            ],
            "amounts": [
                "Encryption: AES-256 (At Rest) & TLS 1.3 (In Transit)",
                "Password Length: Minimum 14 characters",
                "Session Idle Timeout: 15 minutes",
                "Non-Compliance Vendor Penalty: Up to $50,000 per incident",
            ],
            "clauses": [
                "Clause 3.1 Encryption Mandate (Page 1): All PII and financial PDFs encrypted via AES-256 and TLS 1.3.",
                "Clause 4.2 Access Control & MFA (Page 1): Mandatory phishing-resistant MFA and quarterly 90-day reviews.",
                "Clause 5.4 Incident & Breach Notification (Page 2): Report confirmed security incidents within 72 hours.",
                "Clause 6.1 Data Retention & Deletion (Page 2): Retain audit logs 7 years; purge temporary uploads within 24 hours.",
            ],
        },
        "highlights": ["Type: Security Policy", "Pages: 2", "Breach SLA: 72h | Audit Retention: 7 yrs"],
        "suggested_questions": [
            "What encryption standards, MFA, and session timeout rules are required?",
            "Within how many hours must a security breach be reported and by whom?",
            "How long are audit logs retained versus temporary uploaded documents?",
            "What is FinShield Corp's Q4 stock buyback authorization? (Absence Test)",
        ],
        "parsed_pages": [
            {
                "page_number": 1,
                "section_label": "Page 1",
                "table_count": 1,
                "content": """FINSHIELD CORP - INFORMATION SECURITY & DATA GOVERNANCE POLICY (POL-SEC-003)
Effective Date: January 1, 2026 | Policy Owner: Priya Nair, Chief Information Security Officer (CISO)

Clause 3.1 Encryption Standards
All customer financial documents, backups, and databases must be encrypted at rest using AES-256 and in transit using TLS 1.3.

Clause 4.2 Identity, MFA & Access Control
All production access requires phishing-resistant hardware MFA, minimum 14-character passphrases, and an automatic 15-minute idle session timeout. Privileged permissions are audited every 90 days.

### Extracted Tables:
| Control Domain | Mandatory Standard | Verification Cadence |
| --- | --- | --- |
| Encryption at Rest / Transit | AES-256 / TLS 1.3 | Continuous |
| Access Review | Least Privilege + Hardware MFA | Every 90 Days |
| External Compliance | SOC 2 Type II & ISO 27001 | Annual |
""",
            },
            {
                "page_number": 2,
                "section_label": "Page 2",
                "table_count": 0,
                "content": """Clause 5.4 Incident Response & Breach Notification
The Security Incident Response Team (SIRT) must triage critical alerts within 1 hour. Confirmed personal or financial data breaches must be reported to regulators and affected enterprise customers within 72 hours of discovery.

Clause 6.1 Data Retention & Vendor Penalties
Financial compliance audit logs must be retained for 7 years. Temporary uploaded PDF/DOCX processing files must be purged immediately after indexing (maximum 24 hours). Third-party processors violating confidentiality face contractual penalties up to $50,000 per incident.
""",
            },
        ],
    },
    "cloudops_dr_manual": {
        "doc_id": "sample_cloudops_dr_manual",
        "filename": "CloudOps_DR_Runbook_Manual.pdf",
        "title": "CloudOps Disaster Recovery Manual",
        "category": "Operations Manual",
        "doc_type": "Technical Runbook / Manual",
        "currency": "USD",
        "chart_data": [],
        "summary": (
            "CloudOps Disaster Recovery & Failover Runbook (Rev 4.2, Last Tested October 12, 2026) defines Tier-1 "
            "targets of 15-minute RTO and 5-minute RPO across us-east-1 and us-west-2, with automated DNS failover, "
            "PostgreSQL replica promotion, and a 3-tier incident escalation matrix."
        ),
        "extracted_fields": {
            "names": [
                "CloudOps SRE Team",
                "Daniel Cho (Incident Commander)",
                "AWS us-east-1 (Primary) / us-west-2 (DR)",
            ],
            "dates": [
                "October 12, 2026 (Last Successful DR Drill)",
                "Quarterly (Mandatory Failover Test Schedule)",
                "15 Minutes (Tier-1 RTO Target)",
                "5 Minutes (Tier-1 RPO Target)",
            ],
            "amounts": [
                "Tier-1 RTO: 15 minutes | RPO: 5 minutes",
                "Tier-2 RTO: 2 hours | RPO: 30 minutes",
                "Health Check Threshold: 3 consecutive 10s failures",
                "DR Standby Budget: $18,500/month",
            ],
            "clauses": [
                "Runbook Step 2 (Page 1): Trigger failover if primary health probes fail 3 consecutive 10-second checks.",
                "Runbook Step 3 (Page 2): Promote us-west-2 read replica and verify zero WAL lag > 5 minutes.",
                "Escalation Rule (Page 2): Page VP Engineering if recovery exceeds 10 minutes.",
            ],
        },
        "highlights": ["Type: Operations Manual", "Pages: 2", "Tier-1 RTO: 15m | RPO: 5m"],
        "suggested_questions": [
            "What are the Tier-1 and Tier-2 RTO and RPO recovery targets?",
            "List the exact failover steps when the primary region fails health checks",
            "When was the last DR drill and who is the Incident Commander?",
            "What is the company's employee dental insurance deductible? (Absence Test)",
        ],
        "parsed_pages": [
            {
                "page_number": 1,
                "section_label": "Page 1",
                "table_count": 1,
                "content": """CLOUDOPS DISASTER RECOVERY & FAILOVER RUNBOOK (REV 4.2)
Incident Commander: Daniel Cho | Primary Region: us-east-1 | Standby DR Region: us-west-2
Last Successful DR Drill: October 12, 2026 | Monthly DR Standby Budget: $18,500/month

### Extracted Tables:
| Service Tier | Recovery Time Objective (RTO) | Recovery Point Objective (RPO) | Failover Mode |
| --- | --- | --- | --- |
| Tier-1 (Auth, RAG API, Payments) | 15 minutes | 5 minutes | Automated DNS + Replica |
| Tier-2 (Reporting & Exports) | 2 hours | 30 minutes | Warm Standby |

Procedure Step 1 & 2 - Detection & Trigger
Automated failover triggers if /health probes fail 3 consecutive checks spaced 10 seconds apart across two availability zones.
""",
            },
            {
                "page_number": 2,
                "section_label": "Page 2",
                "table_count": 0,
                "content": """Procedure Step 3 - Database Promotion & DNS Cutover
Promote the us-west-2 read replica after confirming WAL replication lag is under 5 minutes. Switch Route53 weighted routing to 100% us-west-2 and verify API HTTP 200 status.

Escalation Matrix
- 0-5 min: On-Call SRE + Incident Commander (Daniel Cho)
- >10 min unresolved: Escalate immediately to VP of Engineering
- Quarterly drills are mandatory for all Tier-1 services.
""",
            },
        ],
    },
}


def ensure_sample_pdfs():
    """Creates real .pdf files in backend/sample_datasets/ for drag-and-drop testing."""
    os.makedirs(SAMPLE_PDF_DIR, exist_ok=True)
    created = []
    for item in SAMPLE_CATALOG.values():
        pdf_path = os.path.join(SAMPLE_PDF_DIR, item["filename"])
        pages_lines = [p["content"].splitlines() for p in item["parsed_pages"]]
        write_multipage_pdf(pdf_path, pages_lines)
        created.append(pdf_path)
    return created


if __name__ == "__main__":
    paths = ensure_sample_pdfs()
    print(f"Generated {len(paths)} sample PDFs in {SAMPLE_PDF_DIR}")
