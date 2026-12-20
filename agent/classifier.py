"""
RecoverX — Failure Classifier
=============================
Maps Razorpay error details to high-level FailureClass using the
decline_codes.yaml taxonomy.

This is a deterministic rules engine. 
"""

import yaml
from typing import Optional
from config import settings
from models import FailureClass
import logging

logger = logging.getLogger(__name__)

# Load taxonomy
_TAXONOMY = {}
try:
    with open(settings.DECLINE_CODES_YAML, "r", encoding="utf-8") as f:
        _data = yaml.safe_load(f)
        _TAXONOMY = _data.get("decline_codes", {})
except Exception as e:
    logger.error("Failed to load decline_codes.yaml taxonomy: %s", e)


def classify_by_taxonomy(
    error_reason: str,
    error_code: str,
    error_description: str,
) -> tuple[Optional[FailureClass], Optional[str]]:
    """Look up error in the taxonomy YAML."""
    reason = (error_reason or "").lower()
    if reason in _TAXONOMY:
        entry = _TAXONOMY[reason]
        desc = entry.get("description", "Known taxonomy failure")
        desc_lower = (error_description or "").lower()
        
        # Subscription/Mandate failures take precedence over generic authentication failures
        if "mandate" in reason or "subscription" in reason or "afa_required" in reason or "subscription" in desc_lower or "recurring" in desc_lower or "mandate" in desc_lower:
            return FailureClass.SUBSCRIPTION_FAILED, desc

        if "insufficient_funds" in reason:
            return FailureClass.INSUFFICIENT_FUNDS, desc
        elif "card_expired" in reason or "card_blocked" in reason:
            return FailureClass.CARD_EXPIRED, desc
        elif "authentication_failed" in reason or "invalid_otp" in reason:
            return FailureClass.AUTHENTICATION_FAILED, desc
        elif "payment_cancelled" in reason or "abandoned" in reason:
            return FailureClass.PAYMENT_CANCELLED, desc
        elif "timeout" in reason:
            return FailureClass.UPI_TIMEOUT, desc
        elif "gateway" in reason or "network" in reason or "processing" in reason or "unavailable" in reason:
            return FailureClass.GATEWAY_ERROR, desc
        elif "bank" in reason:
            return FailureClass.BANK_DECLINE, desc
    
    return None, None


def classify_by_heuristics(
    error_code: str,
    error_description: str,
    error_source: str,
    error_step: str,
    error_reason: str,
    method: str
) -> tuple[FailureClass, str]:
    """Fallback heuristics for errors not in taxonomy."""
    code = (error_code or "").upper()
    desc = (error_description or "").lower()
    source = (error_source or "").lower()
    step = (error_step or "").lower()
    reason = (error_reason or "").lower()
    m = (method or "").lower()

    if m == "upi" and ("timeout" in desc or reason == "payment_timeout" or "timed out" in desc):
        return FailureClass.UPI_TIMEOUT, "UPI transaction timed out before user could complete authorization."

    if "insufficient" in desc or reason == "insufficient_funds" or "balance" in desc:
        return FailureClass.INSUFFICIENT_FUNDS, "Payment failed due to insufficient funds in customer's account."

    if "expired" in desc or reason == "card_expired" or "invalid card" in desc:
        return FailureClass.CARD_EXPIRED, "Customer's card has expired or card details are invalid."

    if "cancelled" in desc or reason == "payment_cancelled" or "dismissed" in desc:
        return FailureClass.PAYMENT_CANCELLED, "Customer closed the checkout window or cancelled the payment."

    if "subscription" in desc or "recurring" in desc or "mandate" in desc:
        return FailureClass.SUBSCRIPTION_FAILED, "Recurring subscription or mandate payment failed and needs a customer update."

    if "otp" in desc or reason in ("invalid_otp", "authentication_failed") or "auth" in step:
        return FailureClass.AUTHENTICATION_FAILED, "Authentication failed. Likely incorrect OTP entered by the customer."

    if "bank" in desc or reason == "gateway_technical_error" or source == "gateway":
        return FailureClass.BANK_DECLINE, "Payment declined by the customer's issuing bank or network provider."

    if code == "GATEWAY_ERROR":
        return FailureClass.GATEWAY_ERROR, "A transient error occurred at the payment gateway level."

    return FailureClass.UNKNOWN, f"Unknown payment failure. Code: {error_code}, Reason: {error_reason}"


def classify_failure(
    error_code: str,
    error_description: str,
    error_source: str,
    error_step: str,
    error_reason: str,
    method: str
) -> tuple[FailureClass, str, str]:
    """
    Main classification function.
    Returns: (FailureClass, rationale, diagnosis_path)
    """
    f_class, rationale = classify_by_taxonomy(error_reason, error_code, error_description)
    
    if f_class:
        return f_class, rationale, "RULES_ENGINE"
        
    f_class, rationale = classify_by_heuristics(
        error_code, error_description, error_source, error_step, error_reason, method
    )
    
    return f_class, rationale, "RULES_ENGINE"

