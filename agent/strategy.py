"""
RecoverX — Strategy Selector & Policy Engine
=============================================
Determines recovery strategy based on failure classification and bounds.
Loads thresholds from config/policy.yaml.
Enforces deterministic safety gates (fraud, max_retries, negative EV, high value).
"""

import yaml
from typing import Optional
from models import FailureClass, RecoveryStrategy, ActionStatus
from config import settings
from agent.next_best_action import POLICY_CANDIDATES
import logging

logger = logging.getLogger(__name__)

# Load policy config
_POLICY = {}
try:
    with open(settings.POLICY_YAML, "r", encoding="utf-8") as f:
        _POLICY = yaml.safe_load(f)
except Exception as e:
    logger.error("Failed to load policy.yaml: %s", e)


class StrategyResult:
    def __init__(
        self,
        strategy: RecoveryStrategy,
        status: ActionStatus,
        max_retries: int,
        rationale: str,
        is_bounded: bool = False
    ):
        self.strategy = strategy
        self.status = status
        self.max_retries = max_retries
        self.rationale = rationale
        self.is_bounded = is_bounded


def get_max_retries(failure_class: str) -> int:
    """Read max_retries from policy.yaml."""
    retry_config = _POLICY.get("max_retries", {})
    return retry_config.get(failure_class, retry_config.get("default", 3))


def determine_strategy(
    failure_class: FailureClass,
    previous_retries: int,
    amount_paise: int,
    proposed_strategy: RecoveryStrategy | None = None,
    fraud_probability: float = 0.0,
    net_opportunity_score: int = 1,
    promise_to_pay_active: bool = False,
) -> StrategyResult:
    """Enforces rules and returns the corresponding RecoveryStrategy."""

    # Define base strategy and rationale for each failure class
    # (max_retries is now dynamically loaded from policy.yaml)
    rules = {
        FailureClass.UPI_TIMEOUT: {
            "strategy": RecoveryStrategy.RETRY_PAYMENT_LINK,
            "rationale": "UPI timeout detected. Generating a new short-lived payment link so customer can retry."
        },
        FailureClass.AUTHENTICATION_FAILED: {
            "strategy": RecoveryStrategy.RETRY_PAYMENT_LINK,
            "rationale": "OTP/3DS authentication failed. Providing a new payment session checkout link."
        },
        FailureClass.PAYMENT_CANCELLED: {
            "strategy": RecoveryStrategy.RETRY_PAYMENT_LINK,
            "rationale": "Customer abandoned checkout. Generating a single retry checkout link with payment reminder."
        },
        FailureClass.INSUFFICIENT_FUNDS: {
            "strategy": RecoveryStrategy.ALTERNATE_METHOD_LINK,
            "rationale": "Insufficient funds in current method. Generating alternate payment link to allow cards/netbanking."
        },
        FailureClass.CARD_EXPIRED: {
            "strategy": RecoveryStrategy.ALTERNATE_METHOD_LINK,
            "rationale": "Stale/Expired card used. Generating link to allow update or selection of another payment method."
        },
        FailureClass.BANK_DECLINE: {
            "strategy": RecoveryStrategy.RETRY_PAYMENT_LINK,
            "rationale": "Bank declined the transaction. Regenerating link for retry or alternative method."
        },
        FailureClass.GATEWAY_ERROR: {
            "strategy": RecoveryStrategy.RETRY_PAYMENT_LINK,
            "rationale": "Transient gateway failure. Will retry creating payment link."
        },
        FailureClass.SUBSCRIPTION_FAILED: {
            "strategy": RecoveryStrategy.REQUEST_MANDATE_UPDATE,
            "rationale": "Subscription charge failed. Sending reminder to update mandate details manually."
        },
        FailureClass.SUBSCRIPTION_PENDING: {
            "strategy": RecoveryStrategy.REQUEST_MANDATE_UPDATE,
            "rationale": "Subscription is pending after a failed charge. Preserve Razorpay retry behaviour and request a mandate update."
        },
        FailureClass.SUBSCRIPTION_HALTED: {
            "strategy": RecoveryStrategy.REQUEST_MANDATE_UPDATE,
            "rationale": "Subscription retries are exhausted. Request a payment-method or mandate update; do not auto-charge."
        },
        FailureClass.CHECKOUT_ABANDONED: {
            "strategy": RecoveryStrategy.RETRY_PAYMENT_LINK,
            "rationale": "Checkout was abandoned. Create one short-lived recovery link."
        },
        FailureClass.RECEIVABLE_OVERDUE: {
            "strategy": RecoveryStrategy.COLLECT_RECEIVABLE_LINK,
            "rationale": "Receivable is overdue. Create a time-bound collection link and record any customer promise to pay."
        },
        FailureClass.UNKNOWN: {
            "strategy": RecoveryStrategy.ESCALATE_TO_HUMAN,
            "rationale": "Unidentified failure class. Escalating to manual merchant support team."
        }
    }

    rule = rules.get(failure_class, {
        "strategy": RecoveryStrategy.ESCALATE_TO_HUMAN,
        "rationale": "Unknown failure class fallback. Escalating to human."
    })
    
    max_retries = get_max_retries(failure_class.name)

    # 1. Gate: Minimum Recovery Amount
    if amount_paise < settings.MIN_RECOVERY_AMOUNT_PAISE:
        return StrategyResult(
            strategy=RecoveryStrategy.NO_ACTION,
            status=ActionStatus.SKIPPED,
            max_retries=max_retries,
            rationale=f"Skipped recovery: amount (Rs. {amount_paise/100:.2f}) is below minimum limit of Rs. {settings.MIN_RECOVERY_AMOUNT_PAISE/100:.2f}.",
            is_bounded=True
        )

    # 2. Gate: Fraud Block Threshold
    if fraud_probability >= settings.FRAUD_BLOCK_THRESHOLD:
        return StrategyResult(
            strategy=RecoveryStrategy.NO_ACTION,
            status=ActionStatus.SKIPPED,
            max_retries=max_retries,
            rationale=f"RISK_THRESHOLD_EXCEEDED: Fraud probability ({fraud_probability:.2f}) exceeds block threshold ({settings.FRAUD_BLOCK_THRESHOLD:.2f}).",
            is_bounded=True
        )

    # 3. Gate: Promise-to-Pay active
    if promise_to_pay_active:
        return StrategyResult(
            strategy=RecoveryStrategy.NO_ACTION,
            status=ActionStatus.PROMISE_ACTIVE,
            max_retries=max_retries,
            rationale="PROMISE_ACTIVE: Automated collection paused due to active customer promise-to-pay.",
            is_bounded=True
        )

    # 4. Gate: Negative Expected Value
    if net_opportunity_score <= 0 or proposed_strategy == RecoveryStrategy.NO_ACTION:
        return StrategyResult(
            strategy=RecoveryStrategy.NO_ACTION,
            status=ActionStatus.SKIPPED,
            max_retries=max_retries,
            rationale="NO_ACTION selected: Expected recovery value is lower than intervention cost and friction.",
            is_bounded=True
        )

    # A model-ranked candidate is accepted only when it is in the policy's explicitly allowed alternatives
    allowed = POLICY_CANDIDATES.get(failure_class, [rule["strategy"]])
    if proposed_strategy in allowed:
        rule = {**rule, "strategy": proposed_strategy,
                "rationale": f"Policy allowed model-ranked candidate: {proposed_strategy.value}. {rule['rationale']}"}

    # 5. Gate: Max Retries Exhausted
    if previous_retries >= max_retries:
        return StrategyResult(
            strategy=RecoveryStrategy.NO_ACTION,
            status=ActionStatus.BOUNDS_EXCEEDED,
            max_retries=max_retries,
            rationale=f"MAX_RETRIES_EXHAUSTED: Current retries ({previous_retries}) reached or exceeded maximum limit of {max_retries}.",
            is_bounded=True
        )

    # 6. Gate: High-Value Approval
    if amount_paise >= settings.REQUIRE_APPROVAL_OVER_PAISE:
        return StrategyResult(
            strategy=rule["strategy"],
            status=ActionStatus.PENDING_APPROVAL,
            max_retries=max_retries,
            rationale=(
                f"Merchant approval required: amount (Rs. {amount_paise/100:.2f}) meets the "
                f"high-value threshold. Proposed action: {rule['strategy'].value}."
            ),
        )

    # Default action passes all gates
    return StrategyResult(
        strategy=rule["strategy"],
        status=ActionStatus.PENDING,
        max_retries=max_retries,
        rationale=rule["rationale"]
    )
