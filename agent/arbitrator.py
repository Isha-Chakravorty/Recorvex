"""
RecoverX — Multi-Signal Arbitrator
=====================================
Prevents multiple simultaneous recovery actions against the same entity.

When a customer/order has >1 open recovery signals, this module:
  1. Computes a priority score for the new signal
  2. Compares it against all existing PENDING/EXECUTING actions
  3. If a higher-priority action already exists → hold the new signal
  4. If the new signal is higher priority → proceed (old ones remain)

Priority formula (from razorpay-internship-hackathon/lib/arbitration.ts):
  priority_score = normalizedAmount × 0.5 + recoverability × 0.3 + domainWeight × 0.2

Domain weights:
  RECEIVABLE_OVERDUE    → 1.0 (highest — commercial relationship)
  SUBSCRIPTION_*        → 0.7 (recurring revenue at stake)
  CHECKOUT_ABANDONED    → 0.5
  PAYMENT_FAILED        → 0.6
  default               → 0.5
"""

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session
from models import PaymentEvent, RecoveryAction, ActionStatus, FailureClass

logger = logging.getLogger(__name__)

# ─── Domain priority weights ──────────────────────────────────────────────────

_DOMAIN_WEIGHT = {
    "RECEIVABLE_OVERDUE":   1.0,
    "SUBSCRIPTION_FAILED":  0.7,
    "SUBSCRIPTION_PENDING": 0.7,
    "SUBSCRIPTION_HALTED":  0.7,
    "PAYMENT_FAILURE":      0.6,
    "CHECKOUT_ABANDONED":   0.5,
    "UPI_TIMEOUT":          0.6,
    "BANK_DECLINE":         0.6,
    "GATEWAY_ERROR":        0.6,
}

# Base recoverability by failure class (0..1)
_BASE_RECOVERABILITY = {
    "UPI_TIMEOUT":          0.85,
    "GATEWAY_ERROR":        0.75,
    "INSUFFICIENT_FUNDS":   0.40,
    "CARD_EXPIRED":         0.10,
    "AUTHENTICATION_FAILED":0.50,
    "PAYMENT_CANCELLED":    0.30,
    "SUBSCRIPTION_FAILED":  0.40,
    "CHECKOUT_ABANDONED":   0.25,
    "RECEIVABLE_OVERDUE":   0.40,
    "BANK_DECLINE":         0.50,
    "UNKNOWN":              0.20,
}

# Max amount for normalization (Rs. 1,00,000 = 10,000,000 paise)
_MAX_AMOUNT_PAISE = 10_000_000


def _priority_score(
    failure_class: str,
    amount_paise: int,
    risk_type: str,
) -> float:
    """Compute a priority score for this signal (0..1)."""
    normalized_amount = min(amount_paise / _MAX_AMOUNT_PAISE, 1.0)
    recoverability = _BASE_RECOVERABILITY.get(failure_class, 0.30)
    domain_weight = _DOMAIN_WEIGHT.get(failure_class, _DOMAIN_WEIGHT.get(risk_type, 0.5))

    score = (
        normalized_amount * 0.5
        + recoverability * 0.3
        + domain_weight * 0.2
    )
    return round(score, 4)


def should_proceed(
    db: Session,
    new_event: PaymentEvent,
    new_failure_class: FailureClass,
) -> tuple[bool, str]:
    """
    Determine whether the new signal should proceed or be held.

    Returns:
        (True, "")           → proceed with recovery pipeline
        (False, reason)      → hold this signal, reason explains why

    Logic:
        Look for PENDING or EXECUTING RecoveryActions on the same
        order_id (or customer email if order_id is absent).
        If a higher-priority action already exists → hold new signal.
    """
    # Build query for existing open actions on same entity
    open_statuses = [ActionStatus.PENDING, ActionStatus.EXECUTING, ActionStatus.SUCCESS]

    query = db.query(RecoveryAction).join(PaymentEvent)

    if new_event.order_id:
        query = query.filter(
            PaymentEvent.order_id == new_event.order_id,
            PaymentEvent.id != new_event.id,
        )
    elif new_event.customer_email:
        query = query.filter(
            PaymentEvent.customer_email == new_event.customer_email,
            PaymentEvent.id != new_event.id,
        )
    else:
        # No entity correlation possible → always proceed
        return True, ""

    query = query.filter(RecoveryAction.status.in_(open_statuses))
    existing_actions = query.all()

    if not existing_actions:
        return True, ""

    # Compute priority of new signal
    new_priority = _priority_score(
        failure_class=new_failure_class.value,
        amount_paise=new_event.amount,
        risk_type=new_event.risk_type or "PAYMENT_FAILURE",
    )

    # Find highest-priority existing action
    max_existing_priority = 0.0
    max_existing_action = None
    for action in existing_actions:
        p = _priority_score(
            failure_class=action.failure_class.value,
            amount_paise=action.event.amount,
            risk_type=action.event.risk_type or "PAYMENT_FAILURE",
        )
        if p > max_existing_priority:
            max_existing_priority = p
            max_existing_action = action

    if max_existing_priority >= new_priority:
        reason = (
            f"Multi-signal arbitration: existing action #{max_existing_action.id} "
            f"(failure={max_existing_action.failure_class.value}, "
            f"priority={max_existing_priority:.3f}) "
            f"has equal or higher priority than new signal "
            f"(failure={new_failure_class.value}, priority={new_priority:.3f}). "
            f"New signal held for 24h to prevent simultaneous customer contacts."
        )
        logger.info(
            "Arbitration HOLD | new=%s (%.3f) | existing=%s (%.3f) | order=%s",
            new_failure_class.value, new_priority,
            max_existing_action.failure_class.value, max_existing_priority,
            new_event.order_id,
        )
        return False, reason

    logger.info(
        "Arbitration PROCEED | new=%s (%.3f) > existing=%s (%.3f) | order=%s",
        new_failure_class.value, new_priority,
        max_existing_action.failure_class.value if max_existing_action else "none",
        max_existing_priority,
        new_event.order_id,
    )
    return True, ""
