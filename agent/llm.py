"""
LLM Provider Abstraction for RecoverX

Uses Google Gemini for structured diagnosis. 
Maintains a clean separation between the deterministic core and advisory AI.
"""

import json
from dataclasses import dataclass
from typing import Optional, Protocol

from config import settings
from models import FailureClass


@dataclass(frozen=True)
class LLMDiagnosis:
    category: str
    root_cause: str
    is_recoverable: bool
    urgency: str
    confidence: float
    reasoning: str
    source: str


DIAGNOSIS_PROMPT_V1 = """You are an advisory AI for a payment recovery system.
Analyze this failed payment case and determine the root cause and strategy context.
Note: You are strictly advisory. The deterministic engine will enforce all bounds.

## Case Details
- Decline Class: {failure_class}
- Decline Reason: {decline_reason}
- Error Source: {error_source}
- Error Step: {error_step}
- Payment Method: {payment_method}
- Amount: ₹{amount_inr:,.2f}
- Customer Tier: {customer_tier}
- Prior Attempts on this case: {prior_attempts}

## Your Task
Provide an analysis using this exact JSON schema:
{{
    "category": "soft_decline|hard_decline|fraud_suspected|technical|compliance",
    "root_cause": "concise explanation",
    "is_recoverable": true|false,
    "urgency": "immediate|normal|low",
    "confidence": 0.0-1.0,
    "reasoning": "detailed reasoning for audit trail"
}}
"""


class LLMProvider(Protocol):
    def diagnose(
        self,
        failure_class: str,
        decline_reason: str,
        error_source: str,
        error_step: str,
        payment_method: str,
        amount_paise: int,
        customer_tier: str,
        prior_attempts: int,
    ) -> LLMDiagnosis:
        ...


class GeminiProvider:
    def __init__(self, model_name: str = "gemini-1.5-flash"):
        self.model_name = model_name
        self._client = None

    def _get_client(self):
        if self._client is None:
            from google import genai
            api_key = settings.GEMINI_API_KEY
            if not api_key:
                raise ValueError("GEMINI_API_KEY not set")
            self._client = genai.Client(api_key=api_key)
        return self._client

    def diagnose(
        self,
        failure_class: str,
        decline_reason: str,
        error_source: str,
        error_step: str,
        payment_method: str,
        amount_paise: int,
        customer_tier: str,
        prior_attempts: int,
    ) -> LLMDiagnosis:
        prompt = DIAGNOSIS_PROMPT_V1.format(
            failure_class=failure_class,
            decline_reason=decline_reason or "unknown",
            error_source=error_source or "unknown",
            error_step=error_step or "unknown",
            payment_method=payment_method or "unknown",
            amount_inr=amount_paise / 100,
            customer_tier=customer_tier or "standard",
            prior_attempts=prior_attempts,
        )

        try:
            client = self._get_client()
            response = client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config={
                    "temperature": 0.1,
                    "max_output_tokens": 500,
                },
            )
            text = response.text.strip()
            
            import re
            match = re.search(r'```(?:json)?\s*(.*?)\s*```', text, re.DOTALL)
            if match:
                text = match.group(1).strip()
            else:
                # If no code block, try to parse it directly in case it's pure JSON
                text = text.strip()
            
            data = json.loads(text)
            return LLMDiagnosis(
                category=data.get("category", "ambiguous"),
                root_cause=data.get("root_cause", "Unable to determine root cause"),
                is_recoverable=data.get("is_recoverable", True),
                urgency=data.get("urgency", "normal"),
                confidence=float(data.get("confidence", 0.5)),
                reasoning=data.get("reasoning", "LLM Diagnosis"),
                source="gemini_advisor"
            )
        except Exception as e:
            print(f"[LLM] Diagnosis failed: {e}")
            return self._heuristic_fallback(failure_class, error_source)

    def _heuristic_fallback(self, failure_class: str, error_source: str) -> LLMDiagnosis:
        # Simple heuristic fallback when Gemini is unavailable
        if error_source == "gateway":
            return LLMDiagnosis("technical", "Gateway-side failure. Likely transient.", True, "immediate", 0.6, "Heuristic fallback: gateway error", "fallback")
        elif error_source == "customer":
            return LLMDiagnosis("soft_decline", "Customer-side issue. May resolve with nudge.", True, "normal", 0.5, "Heuristic fallback: customer error", "fallback")
        return LLMDiagnosis("ambiguous", "Unclear failure pattern.", True, "normal", 0.3, "Heuristic fallback: insufficient signal", "fallback")


class MockLLMProvider:
    def diagnose(
        self,
        failure_class: str,
        decline_reason: str,
        error_source: str,
        error_step: str,
        payment_method: str,
        amount_paise: int,
        customer_tier: str,
        prior_attempts: int,
    ) -> LLMDiagnosis:
        return LLMDiagnosis(
            category="technical",
            root_cause="Simulated mock root cause for testing.",
            is_recoverable=True,
            urgency="normal",
            confidence=0.9,
            reasoning="Mock diagnosis.",
            source="mock_advisor"
        )


def get_llm_provider() -> LLMProvider:
    if settings.LLM_PROVIDER == "mock":
        return MockLLMProvider()
    return GeminiProvider(model_name=settings.GEMINI_MODEL)
