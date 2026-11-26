"""Additional realistic documents that share vocabulary with the labelled ones.

They make retrieval harder (no ceiling effect) without contradicting any labelled fact.
"""

IT_FAQ = """---
title: IT Helpdesk FAQ
effective_date: 2026-02-01
owner: IT
---
# IT Helpdesk FAQ

## How do I reset my password?
Open 1Password, select the account and use the "Change password" flow. If you are locked out of your Okta account, contact the IT Helpdesk in the #it-help channel and an agent will verify your identity over video.

## How do I connect to the VPN?
Install the Tailscale client from Self Service and sign in with Okta. The VPN is required only for legacy internal tools; most applications are available directly through Okta.

## My laptop is broken. How do I get a replacement?
Request hardware replacements through the IT portal. Replacement laptops ship within 3 business days. If a device is lost or stolen, IT ships a replacement after the Security team has been notified, and the old device is remotely wiped.

## Can I install my own software?
Software from Self Service can be installed freely. Other software requires an IT ticket so it can be checked against the approved software list.

## Which monitor and peripherals can I order?
Each employee can order one external monitor, a keyboard and a mouse from the equipment catalogue. Additional equipment needs manager approval.
"""

BENEFITS = """---
title: Benefits Overview 2026
effective_date: 2026-01-01
owner: People Operations
---
# Benefits Overview 2026

## Health
Meridian pays 90% of medical, dental and vision premiums for employees and 75% for dependants. Coverage starts on your first day of employment.

## Retirement
Meridian matches 401(k) contributions up to 4% of base salary in the United States, with immediate vesting. Employees in other countries receive an equivalent pension contribution set by local plans.

## Wellbeing
Employees receive a wellbeing stipend of $50 per month that can be used for gym memberships, fitness classes or meditation apps. The Employee Assistance Programme offers six free counselling sessions per year.

## Life and disability
Life insurance of two times base salary and long-term disability insurance are provided at no cost.

## Commuter benefits
Office-based employees can set aside pre-tax income for public transport and parking, up to the legal limit in their country.
"""

ONBOARDING = """---
title: New Hire Onboarding Checklist
effective_date: 2026-01-10
owner: People Operations
---
# New Hire Onboarding Checklist

## Day one
- Collect your laptop and confirm that disk encryption is switched on.
- Set up 1Password and enrol an authenticator app for Okta.
- Join the #announcements and #it-help channels.

## First week
- Complete security awareness training within 14 days of your start date.
- Meet your onboarding buddy and schedule your 30-day check-in with your manager.
- Read the Employee Handbook and the Information Security Policy.

## First month
- Shadow a customer call with the Support or Customer Success team.
- Agree your first-quarter goals with your manager.
"""

VENDOR_POLICY = """MERIDIAN TECHNOLOGIES — VENDOR MANAGEMENT POLICY
Effective 1 May 2025

1. SCOPE
This policy applies to the purchase of any software, service or hardware from a third party.

2. PURCHASE APPROVALS
Purchases up to $10,000 per year require budget-owner approval. Purchases above $10,000 per year require approval from Finance. Multi-year commitments above $100,000 require approval from the CFO.

3. CONTRACTS
All vendor contracts are reviewed by Legal before signature. Auto-renewal clauses must be flagged in the contract register at least 60 days before the renewal date.

4. ONGOING REVIEW
Critical vendors are reviewed annually for financial health and service performance.
"""

ACCEPTABLE_USE = """---
title: Acceptable Use Policy
effective_date: 2025-11-01
owner: Security & Compliance
---
# Acceptable Use Policy

## Personal use
Limited personal use of company equipment is allowed as long as it does not interfere with work or violate any policy.

## Generative AI tools
Employees may use the company-approved AI assistant for work. Do not paste Confidential or Restricted data into public AI tools that are not on the approved software list.

## Prohibited activities
Using company systems for illegal activity, harassment, cryptocurrency mining or circumventing security controls is prohibited.

## Monitoring
Company systems may be monitored for security purposes in accordance with local law.
"""

API_REFERENCE = """---
title: Atlas API Reference (v2)
effective_date: 2026-06-15
owner: Product
---
# Atlas API Reference (v2)

## Authentication
Send your API key in the `Authorization: Bearer <key>` header. Keys are created under Settings → API keys.

## Endpoints
- `GET /v2/shipments` — list shipments, filterable by carrier, status and date range.
- `GET /v2/forecasts/{sku}` — demand forecast for a SKU, returned as weekly buckets.
- `POST /v2/events` — submit shipment or inventory events in batches of up to 500.
- `GET /v2/anomalies` — anomalies detected by Anomaly Radar.

## Pagination
List endpoints use cursor pagination. Pass the `next_cursor` value from a response as the `cursor` parameter to fetch the next page. The maximum page size is 200.

## Errors
Errors return a JSON body with `code` and `message`. Common codes: 400 invalid request, 401 invalid API key, 404 not found, 429 rate limited.
"""

CUSTOMER_ONBOARDING = """---
title: Atlas Customer Onboarding Guide
effective_date: 2026-03-01
owner: Customer Success
---
# Atlas Customer Onboarding Guide

## Timeline
A typical Atlas implementation takes six to eight weeks: two weeks for data integration, two weeks for forecast calibration and two to four weeks for user training and rollout.

## Kick-off
The Customer Success Manager runs a kick-off call to agree success criteria, data sources and the rollout plan.

## Identity setup
Enterprise customers configure single sign-on during week one. The customer's identity team provides the SAML metadata and Meridian enables the connection.

## Go-live
Go-live requires sign-off from the customer's project sponsor after forecast accuracy has been reviewed on two consecutive weekly cycles.
"""

INCIDENT_PROCESS = """---
title: Incident Management Process
effective_date: 2025-12-01
owner: Platform Engineering
---
# Incident Management Process

## Roles
Every major incident has an incident commander, a communications lead and a scribe. The incident commander coordinates the response and decides when the incident is resolved.

## Channels
A dedicated Slack channel named #inc-<date>-<short-name> is created for each incident. A status page update is published for customer-facing incidents.

## Postmortems
A blameless postmortem is written for every customer-facing incident and reviewed within 5 business days. Action items are tracked in Jira with an owner and due date.
"""

CORPORATE_CARD = """MERIDIAN TECHNOLOGIES — CORPORATE CARD POLICY
Effective 1 January 2026

Corporate cards are issued to employees who travel regularly or manage team budgets. The standard monthly card limit is $5,000.

Corporate card transactions must be reconciled in Ledgerly by the 10th of the following month. Personal purchases on a corporate card are not permitted; accidental personal charges must be repaid within 14 days.

Lost corporate cards must be frozen immediately in the Ledgerly app and reported to Finance.
"""

OKRS = """---
title: Company OKRs — H2 2026
effective_date: 2026-07-01
owner: Strategy
---
# Company OKRs — H2 2026

## Objective 1: Make Atlas the most trusted forecasting product in mid-market logistics
- Launch Anomaly Radar to all Growth and Enterprise customers.
- Improve weighted forecast accuracy by 3 percentage points.

## Objective 2: Scale efficiently
- Reduce average cloud cost per active workspace by 15%.
- Automate 50% of tier-1 support questions with self-service answers.

## Objective 3: Build a great place to work
- Reach an engagement score of 80 or higher in the autumn survey.
- Roll out the new career framework to every engineering team.
"""

DISTRACTORS = [
    ("it_faq", "IT Helpdesk FAQ", "it-helpdesk-faq.md", "Engineering", "md", IT_FAQ),
    ("benefits", "Benefits Overview 2026", "benefits-overview-2026.md", "HR & People Ops", "md", BENEFITS),
    ("onboarding", "New Hire Onboarding Checklist", "new-hire-onboarding.md", "HR & People Ops", "md", ONBOARDING),
    ("vendor", "Vendor Management Policy", "vendor-management-policy.txt", "Security & Compliance", "txt", VENDOR_POLICY),
    ("aup", "Acceptable Use Policy", "acceptable-use-policy.md", "Security & Compliance", "md", ACCEPTABLE_USE),
    ("api_ref", "Atlas API Reference (v2)", "atlas-api-reference-v2.md", "Product Documentation", "md", API_REFERENCE),
    ("cust_onboarding", "Atlas Customer Onboarding Guide", "atlas-customer-onboarding.md", "Product Documentation", "md", CUSTOMER_ONBOARDING),
    ("incident_process", "Incident Management Process", "incident-management-process.md", "Engineering", "md", INCIDENT_PROCESS),
    ("corp_card", "Corporate Card Policy", "corporate-card-policy.txt", "HR & People Ops", "txt", CORPORATE_CARD),
    ("okrs", "Company OKRs — H2 2026", "company-okrs-h2-2026.md", "Engineering", "md", OKRS),
]
