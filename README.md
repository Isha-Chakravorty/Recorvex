# RecoverX — AI Revenue Recovery Control Tower

> **Razorpay AI Buildathon 2026 — Track 03: AI Revenue Recovery**
>
> A safety-first payment recovery control tower that combines deterministic policy enforcement, economic optimization, and AI-assisted diagnosis to recover revenue from failed payments — while ensuring that **AI advises but never authorizes**.

---

## Core Architectural Principle

```
AI can reason about a payment.
AI cannot authorize a payment.
```

Every recovery decision passes through a deterministic policy gate and compliance engine. The Gemini AI layer provides diagnosis and advisory context; it cannot override retry limits, approval thresholds, fraud blocks, or execute API calls directly.

---

## Architecture Overview

```mermaid
flowchart TD
    A[Ingest: Webhooks & Failed Payments] --> B[Classify: Rule-Based Failure Taxonomy]
    B --> C[Score: Network Health + Fraud Probability]
    C --> D[Rank: Net Opportunity Score — NOS]
    D --> E[Diagnose: Gemini AI Advisory — Non-Authoritative]
    E --> F{Policy Gates & Stopping Rules}
    F -- Fraud > 60% --> G1[BLOCKED: Fraud Risk]
    F -- Negative EV --> G2[NO_ACTION: Protect Margins]
    F -- Retries Exceeded --> G3[BOUNDS_EXCEEDED: Quota Cap]
    F -- Active Promise --> G4[PROMISE_ACTIVE: Pause Outreach]
    F -- High Value --> G5[PENDING_APPROVAL: Human Sign-off]
    F -- Compliance Fail --> G6[SKIPPED: Compliance Gate]
    F -- Eligible --> H[Execute: Razorpay Payment Link API]
    H --> I[Audit: SHA-256 Cryptographic Hash Chain]
    I --> J[Reconciliation: payment_link.paid Webhook]
    J --> K[Evaluation: Batch Metrics & Measured Recovery]

    subgraph AI vs Deterministic Boundaries
        L[Gemini Advisor: Diagnosis & Outreach Context — Advisory Only]
        M[Deterministic Core: Policy, Fraud, Bounds, Compliance, Execution]
    end
    D -. Advisory Context .-> L
    L -. Diagnosis Output .-> E
```

---

## Recovery Pipeline

When a payment fails, RecoverX runs a deterministic, multi-stage recovery pipeline:

```
FAILED PAYMENT
      ↓
INGEST & CLASSIFY (Failure Taxonomy from decline_codes.yaml)
      ↓
NETWORK HEALTH (Degradation Detector — payment method health)
      ↓
FRAUD PROBABILITY (Heuristic scoring — fraud gates ≥ 60% block)
      ↓
ECONOMIC SCORING (NOS = P(recovery) × Amount − Cost − Friction)
      ↓
GEMINI AI DIAGNOSIS (Advisory — root cause + strategy context)
      ↓
POLICY GATES (Max retries, minimum amount, negative EV)
      ↓
COMPLIANCE GATES (Quiet hours, contact limits, AFA thresholds)
      ↓
HUMAN APPROVAL IF HIGH VALUE (₹5,000+ threshold)
      ↓
SAFE EXECUTION (Razorpay Payment Link API — mock or test mode)
      ↓
RECOVERY CONFIRMED (payment_link.paid webhook)
      ↓
AUDIT LEDGER (SHA-256 hash chain — tamper-evident)
```

---

## Key Capabilities

### 1. Net Opportunity Scoring (NOS)

Instead of blindly retrying every failed payment, RecoverX ranks candidates by expected economic value:

$$\text{NOS} = P(\text{Recovery}) \times (1 - P(\text{Fraud})) \times \text{NetworkHealth} \times \text{Amount} - \text{InterventionCost} - \text{FrictionPenalty}$$

- **Explicit `NO_ACTION`**: When all candidates yield negative expected value, the engine explicitly outputs `NO_ACTION` to protect merchant margins.
- **Cost & Friction Penalties**: Distinct weightings for instant retries, payment links, alternate method links, and mandate updates.

### 2. Payment Network Degradation Detector

- Tracks a rolling window of recent transactions per payment method (UPI, Card, Netbanking, Wallet).
- Flags `MODERATE` (>7% drop) and `CRITICAL` (>15% drop) outages.
- Suppresses retries on degraded networks and recommends alternative payment methods.

### 3. Gemini AI Advisory (Non-Authoritative)

- Gemini diagnoses failure root cause and provides strategy context for each case.
- LLM output flows into `ai_advice` fields (advisory strings) — it never sets `status`, `compliance_checks_passed`, or triggers execution directly.
- Hardened JSON extraction: regex-based parsing with graceful fallback to deterministic heuristics if Gemini is unavailable, times out, or returns malformed output.
- Prompt injection resilience: malicious strings in payment fields are passed to Gemini but cannot alter deterministic outcomes.

### 4. Safety Gates (Deterministic — Cannot Be Overridden by AI)

| Gate | Trigger | Outcome |
|---|---|---|
| Minimum Amount | Amount < ₹1 | `SKIPPED` |
| Fraud Block | Fraud probability ≥ 60% | `SKIPPED` |
| Max Retries | Attempts ≥ policy limit | `BOUNDS_EXCEEDED` |
| Negative EV | NOS ≤ 0 | `NO_ACTION` |
| Promise-to-Pay | Active customer promise | `PROMISE_ACTIVE` |
| High Value | Amount ≥ ₹5,000 | `PENDING_APPROVAL` |
| Compliance | Contact limits, quiet hours | `SKIPPED` |

### 5. Human-in-the-Loop Approval Queue

- High-value recovery actions (≥ ₹5,000 / 500,000 paise) are quarantined as `PENDING_APPROVAL`.
- Operators review proposed strategy, NOS breakdown, and AI diagnosis before authorizing execution.

### 6. Cryptographic Audit Trail

- Every stage (CLASSIFY → STRATEGIZE → COMPLIANCE_CHECK → EXECUTE → RECOVER) writes an immutable, timestamped log entry.
- Each entry is chained using SHA-256: $H_i = \text{SHA256}(H_{i-1} \| \text{step} \| \text{payload})$.
- Chain integrity can be verified via `/api/audit-trail/{id}/verify`.
- PII (email, phone) is redacted before persisting to the audit log.

### 7. Strategy Comparator

- All policy-eligible candidate strategies are scored and ranked by NOS.
- The Decision Inspector displays the full candidate ranking, rejected alternative reasons, and policy constraints — giving full decision explainability without reading source code.

---

## Project Structure

```
recoverx/
├── agent/              # Recovery pipeline, NOS scoring, fraud & compliance gates, Gemini AI advisory
├── api/                # FastAPI routers (cases, webhooks, events, metrics, audit, policies, dashboard)
├── config/             # YAML policy, compliance, and decline-code taxonomy configs
├── docs/               # API documentation (API.md) and demo script (DEMO_SCRIPT.md)
├── frontend/           # React + Vite Control Tower UI
├── prototype/          # Standalone Node/Express/TypeScript prototype server
├── razorpay_client/    # Razorpay SDK wrapper (mock & test modes)
├── simulator/          # Synthetic A/B experiment and batch evaluation tools
├── static/             # Static single-file Operations Console HTML dashboard
├── tests/              # Pytest unit and end-to-end test suite
├── config.py           # Application settings loader
├── database.py         # SQLAlchemy database setup
├── main.py             # FastAPI application entrypoint
├── models.py           # SQLAlchemy ORM models
├── pytest.ini          # Pytest configuration
└── requirements.txt    # Python dependencies
```

For endpoint details, see [docs/API.md](docs/API.md). For a walkthrough demo, see [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

---

## Operations Console (Control Tower UI)

A premium dark-mode React/Vite Control Tower frontend provides operator visibility:

- **Control Tower**: Revenue at Risk, Net Value Protected, Recovery Rate, Recovery Pipeline funnel.
- **Cases Workspace**: Full list of recovery cases with filtering by status and failure class.
- **Decision Inspector**: Per-case view showing AI diagnosis, candidate strategies, NOS breakdown, safety gates, and audit trail.
- **Analytics**: Recovery funnel, segment breakdown (Standard/Growth/Enterprise), model calibration.
- **Network Health**: Payment method health status with degradation detection.
- **Audit Ledger**: Append-only cryptographic audit trail with tamper-verification.
- **Approval Queue**: High-value actions awaiting merchant authorization.

---

## Runtime Modes

Configured via `RAZORPAY_MODE` in `.env`:

### Mock Mode (`RAZORPAY_MODE=mock`, Default)
- Zero external dependencies. Works fully offline.
- Simulates payment link creation, checkout pages, and webhook confirmations locally.
- Intended for local development, demos, and benchmarking.

### Razorpay Test Mode (`RAZORPAY_MODE=test`)
- Communicates with Razorpay's sandbox API using `razorpay-python`.
- Generates real Razorpay Payment Links (`https://rzp.io/i/...`).
- Verifies `X-Razorpay-Signature` HMAC-SHA256 headers on incoming webhooks.
- **Live keys are explicitly rejected at startup** — this repository only supports `mock` and `test` modes.

---

## Setup & Local Execution

```bash
# 1. Clone
git clone <your-repo-url>
cd recoverx

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env — set GEMINI_API_KEY for AI diagnosis (optional, falls back to heuristics)
# Set RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET for Razorpay test mode (optional)

# 4. Start backend
uvicorn main:app --reload --host 127.0.0.1 --port 8000

# 5. Start frontend (separate terminal)
cd frontend
npm install
npm run dev
# Open http://localhost:5173

# 6. Run tests
pytest -v

# 7. Optional: Run batch evaluation
python -m simulator.batch_eval --batch 50 --seed 42
```

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Serves the Operations Console (static dashboard) |
| `POST` | `/webhook/razorpay` | Ingests `payment.failed` and `payment_link.paid` webhooks |
| `GET` | `/api/stats` | Recovery KPIs and runtime mode |
| `GET` | `/api/events` | Stream of recent payment events and actions |
| `GET` | `/api/analytics/funnel` | 4-stage recovery funnel and drop-off accounting |
| `GET` | `/api/analytics/segments` | Segment performance (Standard, Growth, Enterprise) |
| `GET` | `/api/network/degradation-status` | Payment network health per method |
| `GET` | `/api/actions/pending-approvals` | High-value actions awaiting sign-off |
| `POST` | `/api/actions/{id}/approve` | Approve a high-value recovery action |
| `POST` | `/api/actions/{id}/reject` | Reject/cancel a recovery action |
| `GET` | `/api/audit-trail/{id}` | Cryptographic audit trail for an action |
| `GET` | `/api/audit-trail/{id}/verify` | Verify SHA-256 hash chain integrity |
| `GET` | `/api/model/metrics` | ROC-AUC, Brier score, and decile calibration |
| `POST` | `/api/experiments/simulate` | Run synthetic A/B benchmark (95% CI) |
| `POST` | `/demo/simulate` | Dispatch simulated failure scenarios (mock mode) |
| `POST` | `/demo/batch-evaluation` | 50-event batch evaluation benchmark |
| `POST` | `/demo/reset` | Reset local mock state |

---

## Security & Compliance

1. **Deterministic Authority**: Retry caps, fraud blocks, high-value approval gates, compliance checks, and execution authorization are 100% deterministic code. LLM output cannot override them.
2. **PII Scrubbing**: Email and phone numbers are redacted before persisting to the audit log.
3. **Outbox Reliability**: Webhooks are persisted to a durable transactional outbox before processing.
4. **Non-Custodial**: RecoverX only generates payment links. It never stores payment credentials or initiates unauthorized debits.
5. **Fail-Closed Executor**: If `compliance_checks_passed` is `False`, execution is hard-blocked regardless of strategy status.
6. **API Key Safety**: Live Razorpay keys (`rzp_live_...`) are rejected at startup. No real payment execution in demo mode.

---

## Attribution & References

RecoverX was built for the Razorpay AI Buildathon 2026. During development, the following open-source repositories were studied as references:

| Repository | Relationship |
|---|---|
| `razorpay-ai-revenue-recovery-agent` (modiviveks) | **Primary foundation**: NOS/economic scoring architecture, cryptographic audit trail design, SHA-256 hash chain, payment link recovery flow — RecoverX is an enhanced fork of this repository. |
| `Revenue-guard` (benny-daniel6) | **Compliance design reference**: RBI-principle-modeled compliance engine pattern (quiet hours, AFA thresholds, contact limits) — adapted and extended in `agent/compliance.py`. |
| `RevGuard-AI` | **ML fraud approach studied**: Alternative ML-based fraud detection pattern reviewed; RecoverX uses deterministic heuristic-based fraud scoring instead. |
| Other Buildathon repos | Architecture, recovery flow, and UI patterns studied as inspiration. No direct code reuse. |

---

## License

MIT License — Copyright (c) 2026 Isha Chakravorty. See [LICENSE](LICENSE) for details.

---

## Important Note

This is a **hackathon/demo implementation**. All payment processing uses mock or Razorpay test-mode APIs. No real payment credentials are required or stored. The mock checkout simulates the complete recovery flow end-to-end without real money movement.
