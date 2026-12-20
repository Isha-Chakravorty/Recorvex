# RecoverX — API Documentation

This document describes the Phase 3B operational backend endpoints for RecoverX. The API is implemented using FastAPI and exposes the core deterministic recovery pipeline via standard REST interfaces.

## 1. Cases (Ingestion & Lifecycle)

### `POST /api/cases`
Ingest a failed payment to initiate a new recovery case.
- **Request Body**:
  - `payment_id` (str, required)
  - `amount_paise` (int, required)
  - `payment_method` (str, required)
  - `failure_code` (str, required)
  - `customer_name` (str, optional)
  - `merchant_segment` (str, optional)
- **Response**: Details of the created `PaymentEvent` and the corresponding `RecoveryAction`, including the initial `action_status` (e.g., `PENDING`, `PENDING_APPROVAL`, `SKIPPED`).

### `GET /api/cases`
Retrieve a paginated list of cases.
- **Query Params**:
  - `limit` (int, default: 50)
  - `offset` (int, default: 0)
- **Response**: Array of nested case objects containing payment, action, and decision details.

### `GET /api/cases/{case_id}`
Retrieve detailed information about a specific case, including its full audit trail.
- **Response**: Nested case object with `audit_history`.

### `GET /api/cases/{case_id}/decision`
Retrieve the detailed decision payload (economic scoring, fraud probability, policy constraints) for the case's recovery action.

### `POST /api/cases/{case_id}/approve`
Provide merchant sign-off for a case that is in the `PENDING_APPROVAL` state (e.g., high value recovery).
- **Headers**:
  - `x-actor-id` (str, required)
  - `x-actor-role` (str, required)
- **Request Body**:
  - `reason` (str, optional)
- **Response**: Transitioned action status (typically `PENDING`).

### `POST /api/cases/{case_id}/reject`
Reject a case in the `PENDING_APPROVAL` state.
- **Headers**:
  - `x-actor-id` (str, required)
  - `x-actor-role` (str, required)
- **Request Body**:
  - `reason` (str, optional)
- **Response**: Transitioned action status (`REJECTED`).

### `POST /api/cases/{case_id}/execute`
Idempotent execution wrapper for a pending recovery action. Generates actual payment links via the Razorpay API if applicable.
- **Response**: Result of the execution (e.g., `SUCCESS` and `new_payment_link`).

---

## 2. Metrics (Dashboard & KPIs)

### `GET /api/metrics/kpi`
Returns top-level key performance indicators.
- **Response**:
  - `total_failed_payments`
  - `total_recovered_amount_paise`
  - `overall_recovery_rate`

### `GET /api/metrics/health`
Returns the real-time network health degradation score.
- **Response**: `degradation_score` (float between 0.0 and 1.0)

### `GET /api/metrics/funnel`
Returns the funnel statistics for recovery actions.
- **Response**: Counts grouped by `action_status` (e.g., `PENDING`, `SUCCESS`, `SKIPPED`, `FAILED`).

---

## 3. Auditing & Compliance

### `GET /api/audit`
Retrieve a global list of all audit trail logs across all cases, ordered by newest first.
- **Query Params**:
  - `limit` (int, default: 50)
  - `offset` (int, default: 0)

### `GET /api/audit/verify`
(Internal/Compliance) Verifies the cryptographically hashed audit chain for integrity.

---

## 4. Policies

### `GET /api/policies/active`
Returns the currently loaded business policies and thresholds from `config/policy.yaml`.
- **Response**: JSON representation of the active policy configuration (e.g., max retries, minimum recovery amount, fraud block threshold).
