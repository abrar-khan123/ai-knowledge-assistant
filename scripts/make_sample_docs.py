#!/usr/bin/env python3
"""Generate the polished sample documents for the demo seed and golden-set eval.

All content is fictional (Aurora Systems Ltd). Requires reportlab (dev-only;
the generated PDFs are committed so CI/tests never need this script).
Run from the repo root:  python scripts/make_sample_docs.py
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

OUT = Path(__file__).resolve().parent.parent / "sample_docs"

styles = getSampleStyleSheet()
H1 = ParagraphStyle("DocH1", parent=styles["Heading1"], fontSize=20, spaceAfter=10, textColor="#1a1a2e")
H2 = ParagraphStyle("DocH2", parent=styles["Heading2"], fontSize=14, spaceBefore=14, spaceAfter=6, textColor="#33334d")
BODY = ParagraphStyle("DocBody", parent=styles["BodyText"], fontSize=10.5, leading=15, spaceAfter=6)
LI = ParagraphStyle("DocList", parent=BODY, leftIndent=14, bulletIndent=4)


def build_pdf(path: Path, title: str, sections: list[tuple[str, list[str]]]) -> None:
    """Each section starts on its own page: section N lives on page N."""
    doc = SimpleDocTemplate(str(path), pagesize=A4, topMargin=2 * cm, bottomMargin=2 * cm)
    story: list = [Paragraph(title, H1), Spacer(1, 8)]
    for i, (heading, paragraphs) in enumerate(sections):
        if i > 0:
            story.append(PageBreak())
        story.append(Paragraph(heading, H2))
        for p in paragraphs:
            if p.startswith("- "):
                story.append(Paragraph(p[2:], LI, bulletText="-"))
            else:
                story.append(Paragraph(p, BODY))
    doc.build(story)


# ---------------------------------------------------------------- handbook
handbook_sections = [
    ("1. Working Hours and Remote Work", [
        "Aurora Systems operates on a hybrid schedule. Employees work from the office on Tuesday and Wednesday and may work remotely on the remaining weekdays. Core collaboration hours are 10:00 to 15:00 local time.",
        "Remote employees must be reachable during core hours, keep their calendar public, and attend the Monday standup. Fully remote contracts require director approval and are reviewed every six months.",
    ]),
    ("2. Leave and Holidays", [
        "Full-time employees receive 24 days of paid annual leave per year, plus public holidays of their registered work region. Up to 5 unused days may be carried into the next year with manager approval.",
        "Sick leave does not reduce annual leave. For illnesses longer than three consecutive days, employees provide a medical certificate to People Ops.",
        "Parental leave: primary caregivers receive 16 weeks of paid parental leave and secondary caregivers receive 4 weeks of paid parental leave. Parental leave may start any time within the first twelve months after birth or adoption.",
    ]),
    ("3. Benefits", [
        "Benefits include private health insurance for the employee and immediate family, a 1,200 euro annual learning budget, a monthly commuting allowance of 60 euros, and a matching pension contribution of 5 percent of base salary.",
        "The learning budget covers courses, books and conference tickets. Approvals are submitted through the People Portal and are typically decided within five working days.",
    ]),
    ("4. Expenses and Equipment", [
        "Employees use the corporate expense card for approved purchases only. Personal equipment purchases above 200 euros need prior written approval from the line manager.",
        "Company laptops are replaced every three years. Lost equipment must be reported to IT Security within 24 hours.",
    ]),
    ("5. Code of Conduct", [
        "Aurora Systems expects respectful, harassment-free collaboration. Discrimination on any protected ground is a disciplinary offence.",
        "Conflicts of interest must be declared in writing. Outside consulting for competitors is prohibited; paid speaking engagements are allowed with manager approval.",
    ]),
    ("6. Contact Points", [
        "People Ops: people@aurora-systems.example. IT Security: security@aurora-systems.example. Payroll questions: payroll@aurora-systems.example.",
        "The anonymous ethics hotline operates 24/7 in all office languages.",
    ]),
]

# ------------------------------------------------------------ travel policy
travel_sections = [
    ("1. Booking Rules", [
        "All business travel must be booked through the Aurora Travel Portal at least 7 days before departure. Bookings made less than 7 days in advance require director approval and are reimbursed only with a documented reason.",
        "Flights are booked economy class for trips under 6 hours. For flights longer than 6 hours, premium economy is approved for managers and above. Business class requires VP approval regardless of duration.",
    ]),
    ("2. Hotels and Per Diem", [
        "The nightly hotel limit is 140 euros in Europe and 180 euros in the United States and Singapore. Amounts above the limit are reimbursed only for conference hotels listed on the event page.",
        "The per diem is 45 euros for full travel days and 30 euros for partial days. Per diem covers meals and incidental costs; no receipts are required for per diem amounts.",
    ]),
    ("3. Ground Transport", [
        "Public transport is the default for airport transfers. Taxis or rideshare are reimbursed when public transport is unavailable, when carrying exhibition material, or before 06:00 and after 22:30.",
        "Car rentals require manager approval and must be booked through the portal's partnered agency.",
    ]),
    ("4. Reimbursement and Deadlines", [
        "Expense reports are submitted in the Finance Portal within 30 days of the trip end date. Reports older than 60 days require Finance director approval.",
        "Every expense above 25 euros requires an itemized receipt. Per diem and mileage allowances are exempt from receipts. Mileage is reimbursed at 0.30 euros per kilometer.",
        "Reimbursement is paid with the next payroll run after approval, typically within 10 working days.",
    ]),
    ("5. Cancellations and Changes", [
        "Cancel unused bookings as early as possible; the portal shows each fare's cancellation fee. Non-refundable bookings that go unused are reimbursed only with a medical certificate or force-majeure proof.",
    ]),
]

# --------------------------------------------------------------- product FAQ
faq_sections = [
    ("1. Data Sources and Integrations", [
        "Aurora Insights connects to PostgreSQL, MySQL, Snowflake, BigQuery and any REST API. Files in CSV, XLSX and Parquet format can be uploaded directly.",
        "Each integration runs on a dedicated sync worker. Standard sync interval is 15 minutes; enterprise plans support streaming sources with sub-minute latency.",
    ]),
    ("2. Pricing and Plans", [
        "The Starter plan costs 49 euros per month and includes 3 data sources, 5 dashboards and 2 user seats. The Growth plan costs 199 euros per month with 20 data sources, unlimited dashboards and 15 seats. The Enterprise plan has custom pricing with unlimited sources and SSO.",
        "All paid plans include a 14-day free trial. Startups under two years old receive a 50 percent discount on the Growth plan.",
    ]),
    ("3. Security and Compliance", [
        "Aurora Insights encrypts data in transit with TLS 1.3 and at rest with AES-256. The platform is SOC 2 Type II audited and GDPR compliant, with EU data residency available on request.",
        "Customers can bring their own encryption keys on the Enterprise plan. Audit logs are retained for 400 days.",
    ]),
    ("4. Support and SLA", [
        "Starter includes email support with a 48-hour response target. Growth adds chat support with an 8-hour target. Enterprise includes 24/7 support with a 1-hour response target for severity 1 incidents and a 99.9 percent uptime SLA.",
    ]),
    ("5. Data Retention", [
        "Query results are cached for 24 hours. Uploaded files are retained for 90 days after deletion is requested. Deleted workspaces are purged from backups after 35 days.",
    ]),
]

# ------------------------------------------------------------- security policy
security_sections = [
    ("1. Password and Authentication Policy", [
        "All accounts must use passwords of at least 12 characters with no composition rules, checked against the breached-password list. Password managers are mandatory.",
        "Multi-factor authentication with a hardware key or authenticator app is required for VPN, email, cloud consoles and the production deployment system. SMS-based MFA is not accepted.",
    ]),
    ("2. Data Classification", [
        "Data is classified as Public, Internal, Confidential or Restricted. Customer data and source code are Confidential by default.",
        "Restricted data (payment credentials, encryption keys, health data) may only be stored in the approved secrets manager and never in tickets, documents, chats or local files.",
    ]),
    ("3. Incident Response", [
        "Suspected security incidents are reported to security@aurora-systems.example or the on-call hotline within 1 hour of discovery. Do not attempt to investigate on your own and do not delete evidence.",
        "The incident commander classifies severity: Severity 1 involves customer data exposure and triggers customer notification within 72 hours per GDPR; Severity 2 is internal exposure; Severity 3 is policy violation without exposure.",
    ]),
    ("4. Access Reviews", [
        "Access reviews run quarterly. Managers must confirm or revoke each direct report's access. Production access requires just-in-time elevation with automatic expiry after 4 hours.",
        "Offboarding revokes all access within 2 hours of the termination meeting.",
    ]),
    ("5. Endpoint Security", [
        "Managed devices run full-disk encryption, automatic patching and EDR. Unmanaged devices cannot access Confidential systems.",
        "Report lost devices within 24 hours; remote wipe is executed immediately.",
    ]),
]

# ------------------------------------------------------ onboarding checklist (TXT)
onboarding_txt = """AURORA SYSTEMS - FIRST WEEK ONBOARDING CHECKLIST
====================================================

DAY 1 - ACCOUNTS AND ACCESS
- Confirm your Aurora ID and enable MFA with a hardware key or authenticator app.
- Sign in to email, calendar, the People Portal and the Aurora Travel Portal.
- Meet your onboarding buddy and your line manager.

DAY 2 - DEVELOPMENT ENVIRONMENT
- Request your laptop from IT if not already shipped.
- Install the managed toolchain: IDE, container runtime and the VPN profile.
- Clone the starter repositories and run the local test suite once.

DAY 3 - TEAM AND PROCESS
- Attend the Monday standup and the sprint review.
- Read the Employee Handbook sections on remote work and leave.
- Book your mandatory Security Basics training (due within 14 days).

DAY 4 - CUSTOMER CONTEXT
- Watch the product demo recording for Aurora Insights.
- Shadow one customer support session.

DAY 5 - REVIEW
- Confirm with your manager that all Day 1 to Day 4 items are complete.
- Submit any outstanding expense reports from relocation within 30 days.
- Sign the code of conduct acknowledgement in the People Portal.

QUESTIONS: people@aurora-systems.example
"""

QUESTIONS_BY_DOC = {
    "aurora_employee_handbook.pdf": [
        ("How many weeks of paid parental leave does a primary caregiver receive?", 1),
        ("How many days of paid annual leave do full-time employees get?", 1),
        ("What is the annual learning budget for employees?", 1),
        ("On which days are employees expected in the office?", 1),
    ],
    "aurora_travel_expense_policy.pdf": [
        ("What is the nightly hotel limit in Europe?", 1),
        ("How many days before departure must business travel be booked?", 1),
        ("What is the per diem for a full travel day?", 1),
        ("Within how many days must an expense report be submitted?", 1),
    ],
    "aurora_product_faq.pdf": [
        ("How much does the Growth plan cost per month?", 1),
        ("Which data sources can Aurora Insights connect to?", 1),
        ("What is the uptime SLA on the Enterprise plan?", 1),
        ("How long are audit logs retained?", 1),
    ],
    "aurora_security_policy.pdf": [
        ("What is the minimum password length required by the policy?", 1),
        ("Within how many hours must a suspected security incident be reported?", 1),
        ("How often do access reviews run?", 1),
        ("Is SMS-based multi-factor authentication accepted?", 1),
    ],
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    build_pdf(OUT / "aurora_employee_handbook.pdf", "Aurora Systems - Employee Handbook (2026 Edition)", handbook_sections)
    build_pdf(OUT / "aurora_travel_expense_policy.pdf", "Aurora Systems - Travel and Expense Policy", travel_sections)
    build_pdf(OUT / "aurora_product_faq.pdf", "Aurora Insights - Product FAQ", faq_sections)
    build_pdf(OUT / "aurora_security_policy.pdf", "Aurora Systems - Information Security Policy", security_sections)
    (OUT / "aurora_onboarding_checklist.txt").write_text(onboarding_txt, encoding="utf-8")
    print("Wrote sample documents to", OUT)
    for p in sorted(OUT.iterdir()):
        print(" -", p.name, p.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
