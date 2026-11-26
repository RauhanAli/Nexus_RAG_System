"""Meridian Technologies — fictional demonstration corpus.

All companies, people, figures and policies here are invented for demonstration.
Documents are rendered into real file formats (PDF, DOCX, MD, TXT, CSV) at seed time so
the full extraction pipeline is exercised.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

DEMO_NOTICE = "DEMONSTRATION DATA — Meridian Technologies is a fictional company."


@dataclass
class DemoDoc:
    key: str
    title: str
    filename: str
    source: str
    kind: str
    metadata: dict
    restricted_min_role: str | None = None
    pages: list[list[tuple[str, str]]] = field(default_factory=list)  # PDF: pages of (style, text)
    sections: list[tuple[int, str, list[str]]] = field(default_factory=list)  # DOCX: (level, heading, paragraphs)
    text: str = ""  # md / txt / csv


HANDBOOK_PAGES = [
    [
        ("h1", "Meridian Technologies Employee Handbook — 2026 Edition"),
        ("p", "This handbook applies to all employees of Meridian Technologies worldwide and is effective from 1 January 2026. "
              "Where a local employment contract or regional supplement grants more favourable terms, the local terms prevail. "
              "Team-specific guidelines may add requirements but may not reduce the benefits described here."),
        ("h2", "1. Working hours"),
        ("p", "Meridian operates on flexible hours. Core collaboration hours are 10:00 to 15:00 in your local time zone, and "
              "employees are expected to be reachable during this window. Outside core hours you may arrange your day with your manager. "
              "Overtime for hourly employees must be approved in advance by a manager."),
        ("h2", "2. Probation"),
        ("p", "New employees complete a probation period of three months. During probation the notice period for either party is "
              "two weeks. Managers hold a structured check-in at 30, 60 and 90 days."),
    ],
    [
        ("h2", "3. Paid time off"),
        ("p", "Full-time employees receive 25 days of paid time off (PTO) per calendar year, in addition to public holidays. "
              "PTO accrues monthly at 2.08 days per month. Part-time employees accrue PTO pro rata to their contracted hours."),
        ("p", "Up to 5 unused PTO days may be carried over into the next calendar year. Carried-over days must be used by 31 March, "
              "after which they expire. PTO requests longer than five consecutive days should be submitted at least four weeks in advance."),
        ("h2", "4. Sick leave"),
        ("p", "Employees receive 10 days of paid sick leave per year, separate from PTO. A doctor's note is required for absences "
              "of more than three consecutive working days. Sick leave does not carry over and is not paid out on departure."),
    ],
    [
        ("h2", "5. Parental and family leave"),
        ("p", "Primary caregivers are entitled to 20 weeks of fully paid parental leave. Secondary caregivers are entitled to "
              "8 weeks of fully paid parental leave. Leave may be taken in up to two blocks within 12 months of the birth or adoption."),
        ("p", "Employees become eligible for paid parental leave after 6 months of continuous employment. Employees returning "
              "from parental leave may work a reduced 80% schedule at full pay for their first four weeks back."),
        ("h2", "6. Bereavement leave"),
        ("p", "Employees may take up to 5 days of paid bereavement leave following the death of an immediate family member, "
              "and up to 2 days for extended family."),
    ],
    [
        ("h2", "7. Remote and hybrid work"),
        ("p", "Meridian follows a hybrid model. Employees assigned to an office are expected in the office 2 days per week, "
              "with Tuesday and Thursday as anchor days for team collaboration. Fully remote arrangements require approval from a "
              "Vice President and are reviewed annually."),
        ("p", "Employees working from home receive a one-time home office stipend of $600 and an internet allowance of $50 per month. "
              "Company laptops used outside the office must comply with the Information Security Policy, including disk encryption "
              "and screen lock requirements."),
        ("h2", "8. Learning and development"),
        ("p", "Every employee has an annual learning budget of $1,500 for courses, conferences, books and certifications. "
              "Unused learning budget does not carry over."),
    ],
    [
        ("h2", "9. Expenses and travel"),
        ("p", "Business expenses must be submitted in Ledgerly within 30 days of being incurred. Itemised receipts are required "
              "for any expense over $25. Expenses above $500 require approval from your manager before they are incurred."),
        ("p", "The domestic meal allowance is capped at $75 per day unless the destination appears in the Travel Per-Diem Rates "
              "table, in which case the per-diem rate for that city applies. Book economy class for flights under 6 hours; "
              "premium economy is permitted for flights of 6 hours or longer."),
        ("h2", "10. Code of conduct"),
        ("p", "Employees must act with integrity, treat colleagues with respect and report concerns through the Speak Up channel. "
              "Retaliation against anyone who raises a concern in good faith is prohibited. Questions about this handbook can be sent to "
              "people@meridian.example."),
    ],
]

SECURITY_SECTIONS = [
    (1, "Information Security Policy", [
        "Version 4.2 — effective 1 March 2026. Owner: Security & Compliance. This policy supersedes version 4.1.",
        "This policy applies to all employees, contractors and systems that store or process Meridian or customer data.",
    ]),
    (2, "1. Authentication", [
        "Multi-factor authentication (MFA) is mandatory for every company system that supports it.",
        "Hardware security keys (FIDO2) are required for production infrastructure access and for all administrative consoles.",
        "SMS text messages are not permitted as a second factor. Use an authenticator app or a hardware key instead.",
        "Passwords must be at least 14 characters long and must be stored in the company password manager, 1Password. "
        "Periodic password rotation is not required unless a compromise is suspected.",
    ]),
    (2, "2. Devices and endpoints", [
        "All laptops must use full-disk encryption (FileVault on macOS, BitLocker on Windows).",
        "Screens must lock automatically after 5 minutes of inactivity.",
        "Operating system security updates must be installed within 14 days of release; critical updates within 72 hours.",
        "Customer data must never be stored on personal devices.",
    ]),
    (2, "3. Access management", [
        "Access is granted on the principle of least privilege and must be requested through the access portal.",
        "Managers review the access of their direct reports every quarter.",
        "When an employee leaves Meridian, all system access is revoked within 4 hours of their termination time.",
    ]),
    (2, "4. Data classification", [
        "Data is classified as Public, Internal, Confidential or Restricted.",
        "Restricted data, including customer production data and compensation records, must not leave approved systems.",
        "A vendor security review is required before procuring any SaaS product that will process Confidential or Restricted data.",
    ]),
    (2, "5. Incident reporting", [
        "Suspected security incidents, including lost or stolen devices, must be reported within 1 hour of discovery to "
        "security@meridian.example or the #sec-incidents channel.",
        "Suspicious emails should be reported with the Report Phishing button and must not be forwarded.",
        "The Security team triages every report and will contact the reporter within 2 hours during business hours.",
    ]),
]

RETENTION_V3 = """MERIDIAN TECHNOLOGIES — DATA RETENTION POLICY
Version 3.0 · Effective 1 February 2026 · Supersedes version 2.0 (2023)

1. PURPOSE
This policy defines how long Meridian retains different categories of data and how data is disposed of when the retention period ends.

2. CUSTOMER DATA
Customer data is permanently deleted within 30 days after contract termination. Backups containing that customer data are purged within 90 days after contract termination. Customers may request an export of their data at any time before deletion.

3. LOGS
Application logs are retained for 13 months. Security audit logs are retained for 3 years. Access logs for production systems are retained for 1 year.

4. BUSINESS RECORDS
Financial records, including invoices and tax documents, are retained for 7 years. Support tickets are retained for 3 years after closure. Recordings of sales calls are retained for 12 months.

5. EMPLOYEE RECORDS
Personnel files are retained for 6 years after employment ends. Recruiting records for unsuccessful candidates are deleted after 12 months unless the candidate consents to longer retention.

6. LEGAL HOLD
Retention periods are suspended for any data subject to a legal hold issued by the Legal team.
"""

RETENTION_V2 = """MERIDIAN TECHNOLOGIES — DATA RETENTION POLICY
Version 2.0 · Effective 1 April 2023 · SUPERSEDED by version 3.0 on 1 February 2026

1. CUSTOMER DATA
Customer data is deleted within 90 days after contract termination. Backups are purged within 180 days.

2. LOGS
Application logs are retained for 24 months. Security audit logs are retained for 2 years.

3. BUSINESS RECORDS
Financial records are retained for 7 years. Support tickets are retained for 5 years after closure.

4. EMPLOYEE RECORDS
Personnel files are retained for 7 years after employment ends.
"""

ATLAS_GUIDE = """---
title: Meridian Atlas Platform Guide
version: Atlas 4.x
effective_date: 2026-06-15
---
# Meridian Atlas Platform Guide

Meridian Atlas is a supply-chain analytics platform. It ingests shipment and inventory events from carriers and warehouses, builds demand forecasts, and flags disruptions before they reach customers.

## Plans

Atlas is offered on three plans: Starter, Growth and Enterprise. Enterprise adds single sign-on, SCIM provisioning, data residency options and a 99.9% uptime SLA.

## API access

The REST API is available at `https://api.atlas.meridian.example/v2`. API keys are scoped to a workspace and can be read-only or read-write. API keys expire after 365 days and can be rotated at any time from **Settings → API keys**.

### Rate limits

Rate limits are applied per workspace:

- Starter: 60 requests per minute
- Growth: 600 requests per minute
- Enterprise: 3,000 requests per minute

Requests above the limit receive HTTP 429 with a `Retry-After` header indicating how many seconds to wait.

## Single sign-on

SAML 2.0 and OpenID Connect single sign-on are available on the Enterprise plan. Atlas supports SCIM user provisioning with Okta and Microsoft Entra ID, so users are created and deactivated automatically from your identity provider.

## Forecasting

Demand forecasts are recomputed nightly at 02:00 UTC. The forecast horizon is up to 26 weeks. Forecast accuracy is reported as weighted MAPE on the Forecast Health dashboard.

## Data export

Any dataset can be exported as CSV or Parquet. Scheduled exports to Amazon S3 are available on the Growth and Enterprise plans.

## Data residency

Enterprise customers can choose to host their data in the EU (Frankfurt) or US (Virginia) region. Data does not leave the selected region except for encrypted backups, which are stored in a second region within the same jurisdiction.
"""

RELEASE_NOTES = """---
title: Atlas 4.0 Release Notes
effective_date: 2026-06-01
---
# Atlas 4.0 Release Notes

Released 1 June 2026.

## New: Anomaly Radar

Anomaly Radar continuously scans shipment events and alerts you when lead times or volumes deviate from forecast by more than two standard deviations. Alerts can be routed to email, Slack or a webhook.

## Changes

- The Growth plan rate limit increased from 300 to 600 requests per minute.
- Parquet export is now available on all plans that support exports.
- Forecast horizon extended from 12 to 26 weeks.

## Deprecations

The v1 REST API is deprecated and will be shut down on 31 December 2026. All integrations must migrate to the v2 API before that date. A migration guide is available in the developer portal.
"""

SUPPORT_PROCEDURES = """---
title: Customer Support Procedures
effective_date: 2026-01-15
owner: Customer Support
---
# Customer Support Procedures

These procedures apply to every support engineer handling Meridian Atlas tickets in Zendesk.

## Severity levels

| Severity | Definition | First response | Update cadence |
|---|---|---|---|
| P1 | Production down or data loss | 15 minutes, 24/7 | every 30 minutes |
| P2 | Major degradation, no workaround | 1 hour | every 2 hours |
| P3 | Partial impact, workaround exists | 8 business hours | daily |
| P4 | Question or cosmetic issue | 2 business days | as needed |

For a P1 incident the first response must happen within 15 minutes at any time of day, and the customer receives an update every 30 minutes until the incident is mitigated.

## Escalation

A P1 ticket automatically pages the on-call engineer through PagerDuty. If a P1 or P2 issue has not been mitigated after 2 hours, the Support Lead escalates to the Engineering Manager on duty. The customer's Customer Success Manager owns all executive communication during a P1.

## Identity verification

Before making any account change, verify the requester by sending a confirmation link to the registered admin email address on the account. Never make account changes based on a phone call alone.

## Service credits and refunds

Atlas Enterprise includes a 99.9% monthly uptime SLA. If monthly uptime falls below 99.9%, the customer is eligible for a service credit of 10% of the monthly fee; below 99.0%, the credit is 25%. Customers must request credits within 30 days of the end of the affected month.

Refunds above $5,000 require approval from the VP of Finance. Refunds up to $5,000 can be approved by the Support Lead.
"""

ARCHITECTURE = """---
title: Engineering Architecture Guide
effective_date: 2026-04-10
owner: Platform Engineering
---
# Engineering Architecture Guide

## System overview

Atlas is built as a set of services running on Kubernetes (Amazon EKS):

- **ingestion-gateway** (Go) receives carrier and warehouse events over HTTPS and publishes them to Apache Kafka.
- **forecast-service** (Python) consumes events and produces demand forecasts.
- **api-service** serves the public REST API and the web application.
- PostgreSQL 16 is the system of record, with one primary and two read replicas.
- ClickHouse stores analytical event data; Redis is used for caching and rate limiting.

## Deployment

All services are deployed with ArgoCD using GitOps. Every production release starts as a canary that receives 10% of traffic for 30 minutes; it is promoted automatically if error rate and latency stay within the service's SLO, and rolled back otherwise. Feature flags are managed in LaunchDarkly.

## Code review

Changes require one approving review. Changes to the authentication or billing modules require two approving reviews, one of which must come from a code owner.

## Disaster recovery

PostgreSQL write-ahead logs are archived continuously to a second region. The recovery point objective (RPO) is 15 minutes and the recovery time objective (RTO) is 4 hours. Disaster recovery is rehearsed twice a year.

## On-call

Engineering on-call runs on a weekly rotation with handoff every Monday at 10:00 UTC. The on-call engineer must acknowledge a page within 5 minutes and join the incident channel within 15 minutes for P1 incidents.
"""

SALES_REMOTE = """---
title: Remote Work Guidelines — Sales Team
effective_date: 2025-09-01
owner: Sales Operations
---
# Remote Work Guidelines — Sales Team

These guidelines apply to members of the Sales organisation.

## Office attendance

Sales team members are expected in the office three days per week: Monday, Tuesday and Thursday. Monday is reserved for pipeline reviews and forecast calls.

## Customer visits

Days spent on-site with customers count as office days. Log customer visits in the CRM on the same day.

## Equipment

Sales team members receive a mobile phone allowance of $40 per month in addition to the standard internet allowance.
"""

PER_DIEM = """city,country,lodging_cap,meals_per_day,currency
New York,United States,350,90,USD
San Francisco,United States,330,85,USD
Chicago,United States,260,80,USD
London,United Kingdom,280,85,GBP
Berlin,Germany,190,70,EUR
Frankfurt,Germany,210,70,EUR
Singapore,Singapore,320,90,SGD
Toronto,Canada,280,85,CAD
"""

COMP_BANDS = """level,title,band_min,band_max,currency,bonus_target
L3,Software Engineer,105000,135000,USD,5%
L4,Software Engineer II,130000,165000,USD,8%
L5,Senior Software Engineer,165000,205000,USD,10%
L6,Staff Software Engineer,200000,250000,USD,12%
L7,Principal Software Engineer,245000,305000,USD,15%
M5,Engineering Manager,175000,220000,USD,12%
S4,Account Executive,90000,120000,USD,50% commission
"""

INCIDENT_REPORT = """---
title: Security Incident Report INC-2026-014
effective_date: 2026-02-20
classification: Restricted
---
# Security Incident Report INC-2026-014

## Summary

Between 14 and 15 February 2026 Meridian detected a credential stuffing attack against the Atlas login page. Attackers used email and password pairs leaked from an unrelated third-party breach. 37 customer user accounts were locked as a precaution. No customer data was accessed.

## Root cause

The login endpoint's rate limiting was applied per IP address only. The attack was distributed across more than 4,000 residential IP addresses, which kept each address below the threshold.

## Remediation

- Added per-account and global rate limiting on the login endpoint.
- Enabled breached-password screening at sign-up and password change.
- Required MFA for all workspace administrators on Enterprise plans.

## Status

Closed on 20 February 2026. Owner: Security & Compliance.
"""


def documents() -> list[DemoDoc]:
    return [
        DemoDoc("handbook", "Employee Handbook 2026", "employee-handbook-2026.pdf", "HR & People Ops", "pdf",
                {"effective_date": "2026-01-01", "owner": "People Operations", "version": "2026"}, pages=HANDBOOK_PAGES),
        DemoDoc("security", "Information Security Policy v4.2", "information-security-policy-v4.2.docx", "Security & Compliance", "docx",
                {"effective_date": "2026-03-01", "owner": "Security & Compliance", "version": "4.2"}, sections=SECURITY_SECTIONS),
        DemoDoc("retention_v3", "Data Retention Policy v3", "data-retention-policy-v3.txt", "Security & Compliance", "txt",
                {"effective_date": "2026-02-01", "version": "3.0", "status": "current"}, text=RETENTION_V3),
        DemoDoc("retention_v2", "Data Retention Policy v2 (superseded)", "data-retention-policy-v2-2023.txt", "Security & Compliance", "txt",
                {"effective_date": "2023-04-01", "version": "2.0", "status": "superseded"}, text=RETENTION_V2),
        DemoDoc("atlas", "Meridian Atlas Platform Guide", "atlas-platform-guide.md", "Product Documentation", "md", {}, text=ATLAS_GUIDE),
        DemoDoc("release", "Atlas 4.0 Release Notes", "atlas-4.0-release-notes.md", "Product Documentation", "md", {}, text=RELEASE_NOTES),
        DemoDoc("support", "Customer Support Procedures", "customer-support-procedures.md", "Support Operations", "md", {}, text=SUPPORT_PROCEDURES),
        DemoDoc("architecture", "Engineering Architecture Guide", "engineering-architecture-guide.md", "Engineering", "md", {}, text=ARCHITECTURE),
        DemoDoc("sales_remote", "Remote Work Guidelines — Sales Team", "sales-remote-work-guidelines.md", "HR & People Ops", "md", {}, text=SALES_REMOTE),
        DemoDoc("per_diem", "Travel Per-Diem Rates", "travel-per-diem-rates.csv", "HR & People Ops", "csv",
                {"effective_date": "2026-01-01", "owner": "Finance"}, text=PER_DIEM),
        DemoDoc("comp_bands", "Compensation Bands 2026", "compensation-bands-2026.csv", "HR & People Ops", "csv",
                {"effective_date": "2026-01-01", "owner": "People Operations", "classification": "Restricted"},
                restricted_min_role="admin", text=COMP_BANDS),
        DemoDoc("incident", "Security Incident Report INC-2026-014", "incident-report-inc-2026-014.md", "Security & Compliance", "md", {},
                restricted_min_role="admin", text=INCIDENT_REPORT),
    ] + [DemoDoc(k, t, f, src, kind, {}, text=txt) for k, t, f, src, kind, txt in _distractors()]


def _distractors():
    from app.seed.distractors import DISTRACTORS

    return DISTRACTORS


# ---------------------------------------------------------------------------- renderers


def render_pdf(doc: DemoDoc) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    styles = getSampleStyleSheet()

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawString(56, 30, f"Meridian Technologies — {doc.title} · Page {d.page}")
        canvas.drawString(56, A4[1] - 30, "INTERNAL — " + DEMO_NOTICE)
        canvas.restoreState()

    story = []
    for i, page in enumerate(doc.pages):
        for style, text in page:
            st = {"h1": styles["Title"], "h2": styles["Heading2"], "p": styles["BodyText"]}[style]
            story += [Paragraph(text, st), Spacer(1, 6)]
        if i < len(doc.pages) - 1:
            story.append(PageBreak())
    SimpleDocTemplate(buf, pagesize=A4, title=doc.title, author="Meridian People Operations").build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def render_docx(doc: DemoDoc) -> bytes:
    import docx

    d = docx.Document()
    d.core_properties.title = doc.title
    d.core_properties.author = "Meridian Security & Compliance"
    for level, heading, paras in doc.sections:
        d.add_heading(heading, level=level)
        for p in paras:
            d.add_paragraph(p)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def render(doc: DemoDoc) -> bytes:
    if doc.kind == "pdf":
        return render_pdf(doc)
    if doc.kind == "docx":
        return render_docx(doc)
    return doc.text.encode()
