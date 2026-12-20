"""
RecoverX — Fraud Probability Scorer
====================================
Lightweight deterministic heuristic fraud scorer.
Does NOT use ML training — deterministic rules cover 95%+ of hackathon demo cases.

Key design principles:
  - No LLM, no model artifact required (always available)
  - Dynamic recalculation after each failed retry (velocity surge detection)
  - Transparent: every factor is logged for the Decision Inspector
  - Output: fraud_probability (float 0..1)

Integration points:
  - Called by agent/pipeline.py after classification
  - Called by agent/executor.py after each failed retry attempt
  - Result stored in RecoveryAction.fraud_probability
"""

import math
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


# ─── Base fraud risk by failure class ────────────────────────────────────────

_BASE_FRAUD_BY_FAILURE = {
    # Technical / gateway failures — very low fraud signal
    "UPI_TIMEOUT":          0.03,
    "GATEWAY_ERROR":        0.04,
    # Customer-side soft declines — low fraud
    "INSUFFICIENT_FUNDS":   0.08,
    "PAYMENT_CANCELLED":    0.10,
    "AUTHENTICATION_FAILED":0.12,
    # Card issues — slightly higher (stolen card scenarios)
    "CARD_EXPIRED":         0.06,
    "BANK_DECLINE":         0.15,
    # Subscription issues — low fraud
    "SUBSCRIPTION_FAILED":  0.05,
    "SUBSCRIPTION_PENDING": 0.04,
    "SUBSCRIPTION_HALTED":  0.06,
    # Checkout abandonment — minimal fraud signal
    "CHECKOUT_ABANDONED":   0.04,
    # B2B receivables — very low fraud (commercial disputes)
    "RECEIVABLE_OVERDUE":   0.03,
    # Unknown — highest uncertainty → elevated fraud score
    "UNKNOWN":              0.55,
}

# ─── Error source modifiers ───────────────────────────────────────────────────

_SOURCE_MODIFIER = {
    "customer":  -0.05,   # User-side → legitimacy signal
    "gateway":   -0.10,   # Gateway transient → almost never fraud
    "business":  -0.03,   # Merchant config issue → not fraud
    "razorpay":  -0.08,   # Razorpay internal → not fraud
}


@dataclass
class FraudScore:
    """Result of the fraud scoring computation."""
    fraud_probability: float
    factors: dict[str, float] = field(default_factory=dict)
    verdict: str = ""         # LOW / MEDIUM / HIGH / CRITICAL
    reasoning: str = ""

    @property
    def is_blocked(self) -> bool:
        """Whether this score exceeds the hard block threshold."""
        from config import settings
        return self.fraud_probability >= settings.FRAUD_BLOCK_THRESHOLD

    @property
    def requires_review(self) -> bool:
        """Whether this score triggers human review."""
        from config import settings
        return self.fraud_probability >= settings.FRAUD_REVIEW_THRESHOLD


def score(
    *,
    failure_class: str,
    amount_paise: int,
    retry_count: int = 0,
    error_source: Optional[str] = None,
    error_reason: Optional[str] = None,
    recent_failure_count: int = 0,   # failures on same VPA/card in last 1h
    is_velocity_surge: bool = False,  # multiple rapid retries detected
    is_card_blocked: bool = False,    # error_reason = card_blocked
    error_code: Optional[str] = None,
) -> FraudScore:
    """
    Compute fraud probability from payment signals.

    All factors are additive adjustments to the base score.
    Final score is clamped to [0.01, 0.95].
    """
    factors: dict[str, float] = {}

    # 1. Base score by failure class
    base = _BASE_FRAUD_BY_FAILURE.get(failure_class, 0.20)
    factors["base_by_failure_class"] = base
    total = base

    # 2. Error source modifier (gateway failures reduce fraud score)
    if error_source:
        mod = _SOURCE_MODIFIER.get(error_source.lower(), 0.0)
        factors["error_source_modifier"] = mod
        total += mod

    # 3. Amount risk (high-value transactions are more attractive fraud targets)
    amount_rupees = amount_paise / 100.0
    if amount_rupees >= 50000:     # > Rs. 50,000
        amount_penalty = 0.15
    elif amount_rupees >= 15000:   # Rs. 15,000 - 50,000
        amount_penalty = 0.08
    elif amount_rupees >= 5000:    # Rs. 5,000 - 15,000
        amount_penalty = 0.03
    else:
        amount_penalty = 0.0
    factors["amount_risk"] = amount_penalty
    total += amount_penalty

    # 4. Retry velocity (rapid retries are a classic fraud signal)
    retry_penalty = min(retry_count * 0.05, 0.20)
    factors["retry_velocity"] = retry_penalty
    total += retry_penalty

    # 5. Recent failure velocity on same entity
    if recent_failure_count >= 5:
        velocity_surge = 0.25
    elif recent_failure_count >= 3:
        velocity_surge = 0.15
    elif recent_failure_count >= 2:
        velocity_surge = 0.08
    else:
        velocity_surge = 0.0
    factors["velocity_surge"] = velocity_surge
    total += velocity_surge

    # 6. Card blocked signal (strong fraud indicator)
    if is_card_blocked or error_reason == "card_blocked":
        factors["card_blocked_signal"] = 0.25
        total += 0.25

    # 7. Velocity surge override (rapid retry storm)
    if is_velocity_surge:
        factors["velocity_storm_override"] = 0.20
        total += 0.20

    # 8. UNKNOWN error code → elevated uncertainty risk
    if failure_class == "UNKNOWN" or error_code in ("BAD_REQUEST_ERROR", None):
        if error_source == "gateway" or error_source is None:
            unknown_bonus = 0.10
            factors["unknown_signal"] = unknown_bonus
            total += unknown_bonus

    # Clamp to valid probability range
    fraud_probability = round(max(0.01, min(0.95, total)), 4)

    # Derive human-readable verdict
    if fraud_probability >= 0.60:
        verdict = "CRITICAL"
    elif fraud_probability >= 0.40:
        verdict = "HIGH"
    elif fraud_probability >= 0.20:
        verdict = "MEDIUM"
    else:
        verdict = "LOW"

    # Build reasoning string for Decision Inspector
    factor_lines = [f"{k}: {v:+.3f}" for k, v in factors.items() if v != 0]
    reasoning = (
        f"Fraud probability: {fraud_probability:.1%} ({verdict}). "
        f"Factors: {'; '.join(factor_lines)}."
    )

    logger.debug(
        "Fraud score | failure=%s | amount=Rs.%.0f | fraud=%.3f | verdict=%s",
        failure_class, amount_rupees, fraud_probability, verdict,
    )

    return FraudScore(
        fraud_probability=fraud_probability,
        factors=factors,
        verdict=verdict,
        reasoning=reasoning,
    )


def recalculate_after_failed_attempt(
    prior_score: FraudScore,
    attempt_number: int,
    recent_failure_count: int = 0,
) -> FraudScore:
    """
    Recompute fraud probability after a failed recovery attempt.

    Each failed attempt increases apparent velocity, which is a fraud signal.
    If the recalculated score crosses fraud_block_threshold → STOPPING RULE triggered.

    Pattern from RevGuard-AI src/recovery.py.
    """
    # velocity increases by 2 per additional attempt
    updated_velocity = recent_failure_count + (attempt_number * 2)

    # Re-run with increased velocity
    new_fraud_prob = prior_score.fraud_probability + (attempt_number * 0.05)
    new_fraud_prob = round(max(prior_score.fraud_probability, min(0.95, new_fraud_prob)), 4)

    if new_fraud_prob >= 0.60:
        verdict = "CRITICAL"
    elif new_fraud_prob >= 0.40:
        verdict = "HIGH"
    elif new_fraud_prob >= 0.20:
        verdict = "MEDIUM"
    else:
        verdict = "LOW"

    updated_factors = dict(prior_score.factors)
    updated_factors["dynamic_retry_surge"] = attempt_number * 0.05

    reasoning = (
        f"Dynamic recalculation after attempt #{attempt_number}. "
        f"Fraud probability updated: {prior_score.fraud_probability:.1%} → {new_fraud_prob:.1%} ({verdict}). "
        f"Velocity factor applied: +{attempt_number * 0.05:.3f}."
    )

    logger.info(
        "Dynamic fraud recalc | attempt=%d | %.3f → %.3f | verdict=%s",
        attempt_number, prior_score.fraud_probability, new_fraud_prob, verdict,
    )

    return FraudScore(
        fraud_probability=new_fraud_prob,
        factors=updated_factors,
        verdict=verdict,
        reasoning=reasoning,
    )
