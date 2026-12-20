"""
RecoverX — LLM Diagnosis Agent (Gemini Flash)
================================================
Handles AMBIGUOUS failure codes where the rules engine cannot
confidently classify the decline reason.

The LLM role is STRICTLY LIMITED to:
  - Classifying ambiguous failures into a known DeclineCategory
  - Providing root cause explanation (human-readable)
  - Assigning recommended urgency

The LLM CANNOT:
  - Select actions
  - Override policy or compliance gates
  - Execute payments
  - Determine financial thresholds
  - Override fraud blocks

Fallback: If the LLM is unavailable or returns invalid JSON,
the pipeline falls back to heuristic classification.
"""

import json
import logging
import os
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

# Valid output categories — LLM must pick from this list
VALID_CATEGORIES = {
    "soft_decline",
    "hard_decline",
    "technical_failure",
    "fraud_suspected",
    "compliance_issue",
    "ambiguous",
}

VALID_URGENCIES = {"immediate", "normal", "low"}


@dataclass
class LLMDiagnosis:
    """Result of LLM failure diagnosis."""
    decline_category: str
    root_cause: str
    confidence: float
    recommended_urgency: str
    reasoning: str
    source: str = "llm_gemini_flash"


_SYSTEM_PROMPT = """You are a payment failure diagnostic assistant for an Indian fintech platform using Razorpay.

Your ONLY job is to classify ambiguous payment failures into one of these categories:
- soft_decline: Temporary, likely recoverable (insufficient funds, wrong OTP, network glitch)
- hard_decline: Permanent, requires customer action (expired card, blocked card, closed account)
- technical_failure: System/gateway issue, auto-retryable (timeout, gateway error)
- fraud_suspected: Suspicious activity patterns, high risk
- compliance_issue: Regulatory block (mandate issues, AFA required)
- ambiguous: Cannot determine from available data

You MUST respond with ONLY valid JSON in this exact format (no markdown, no explanation outside JSON):
{
  "decline_category": "<one of the valid categories above>",
  "root_cause": "<1-2 sentence human-readable explanation>",
  "confidence": <float between 0.0 and 1.0>,
  "recommended_urgency": "<immediate|normal|low>",
  "reasoning": "<brief technical reasoning>"
}

RULES:
1. NEVER suggest actions (retry, send SMS, etc.) — only classify
2. NEVER mention specific amounts or customer PII
3. Use urgency=immediate only for technical failures that benefit from instant retry
4. Use urgency=low for hard declines requiring customer action
5. Always return valid JSON — no markdown code blocks"""


def diagnose(
    *,
    error_code: Optional[str],
    error_reason: Optional[str],
    error_source: Optional[str],
    payment_method: Optional[str],
    failure_class_hint: Optional[str],
    retry_count: int = 0,
    recent_failure_count: int = 0,
) -> Optional[LLMDiagnosis]:
    """
    Call Gemini Flash to diagnose an ambiguous payment failure.

    Returns None if:
    - LLM API key not configured
    - LLM returns invalid response
    - Any exception occurs

    Callers MUST handle None gracefully.
    """
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        logger.info("LLM diagnosis skipped: no GEMINI_API_KEY configured")
        return None

    user_prompt = f"""Diagnose this payment failure:

Error Code: {error_code or 'not provided'}
Error Reason: {error_reason or 'not provided'}
Error Source: {error_source or 'not provided'}
Payment Method: {payment_method or 'unknown'}
Classifier Hint: {failure_class_hint or 'UNKNOWN'}
Retry Count: {retry_count}
Recent Failures (same entity, 1h): {recent_failure_count}

Classify this failure and explain the root cause."""

    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(
            model_name="gemini-1.5-flash",
            generation_config={
                "temperature": 0.1,
                "max_output_tokens": 512,
            },
        )

        response = model.generate_content(
            [_SYSTEM_PROMPT, user_prompt],
        )

        raw = response.text.strip()

        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.strip("`").replace("json", "", 1).strip()

        result = json.loads(raw)

        # Validate output
        category = result.get("decline_category", "ambiguous").lower()
        if category not in VALID_CATEGORIES:
            logger.warning("LLM returned invalid category '%s', defaulting to ambiguous", category)
            category = "ambiguous"

        urgency = result.get("recommended_urgency", "normal").lower()
        if urgency not in VALID_URGENCIES:
            urgency = "normal"

        confidence = float(result.get("confidence", 0.5))
        confidence = max(0.0, min(1.0, confidence))

        diagnosis = LLMDiagnosis(
            decline_category=category,
            root_cause=str(result.get("root_cause", "Unable to determine root cause"))[:500],
            confidence=confidence,
            recommended_urgency=urgency,
            reasoning=str(result.get("reasoning", ""))[:500],
            source="llm_gemini_flash",
        )

        logger.info(
            "LLM diagnosis | category=%s | confidence=%.2f | urgency=%s",
            diagnosis.decline_category, diagnosis.confidence, diagnosis.recommended_urgency,
        )
        return diagnosis

    except ImportError:
        logger.info("google-generativeai not installed — LLM diagnosis unavailable")
        return None
    except json.JSONDecodeError as e:
        logger.warning("LLM returned invalid JSON: %s", e)
        return None
    except Exception as e:
        logger.warning("LLM diagnosis failed: %s", e)
        return None


def diagnose_with_fallback(
    *,
    error_code: Optional[str],
    error_reason: Optional[str],
    error_source: Optional[str],
    payment_method: Optional[str],
    failure_class_hint: Optional[str],
    retry_count: int = 0,
    recent_failure_count: int = 0,
) -> LLMDiagnosis:
    """
    Always returns a diagnosis — uses LLM if available, falls back to
    deterministic heuristic if not.
    """
    result = diagnose(
        error_code=error_code,
        error_reason=error_reason,
        error_source=error_source,
        payment_method=payment_method,
        failure_class_hint=failure_class_hint,
        retry_count=retry_count,
        recent_failure_count=recent_failure_count,
    )

    if result is not None:
        return result

    # ── Fallback heuristic ────────────────────────────────────────────────
    # Gateway source → likely technical
    if error_source == "gateway":
        category = "technical_failure"
        urgency = "immediate"
        root_cause = "Gateway-source decline; likely a transient connectivity or bank processing issue."
    # Customer source → soft or hard decline
    elif error_source == "customer":
        category = "soft_decline"
        urgency = "normal"
        root_cause = "Customer-side decline; may be recoverable with customer action."
    # Business source → hard decline
    elif error_source == "business":
        category = "hard_decline"
        urgency = "low"
        root_cause = "Merchant-configuration issue; requires merchant action to resolve."
    # High retry count → possible fraud
    elif retry_count >= 3 or recent_failure_count >= 3:
        category = "fraud_suspected"
        urgency = "low"
        root_cause = "Multiple rapid failure attempts detected; elevated fraud risk."
    else:
        category = "ambiguous"
        urgency = "normal"
        root_cause = "Failure reason could not be determined from available signals."

    return LLMDiagnosis(
        decline_category=category,
        root_cause=root_cause,
        confidence=0.40,  # Lower confidence for fallback
        recommended_urgency=urgency,
        reasoning="Deterministic fallback heuristic (LLM unavailable).",
        source="deterministic_fallback",
    )
