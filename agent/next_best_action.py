"""
RecoverX — Economic Decision Engine
===================================
Ranks eligible recovery candidates by Expected Value.

Formula:
  EV = P(recovery) * (1 - P(fraud)) * Network Health * Amount
  NOS = EV - Intervention Cost - Customer Friction Cost
"""

import yaml
from dataclasses import dataclass, field

from config import settings
from agent.recovery_model import build_features, predict
from models import FailureClass, RecoveryStrategy
import logging

logger = logging.getLogger(__name__)

# Load policy config for costs/friction
_POLICY = {}
try:
    with open(settings.POLICY_YAML, "r", encoding="utf-8") as f:
        _POLICY = yaml.safe_load(f)
except Exception as e:
    logger.error("Failed to load policy.yaml: %s", e)

_ECON = _POLICY.get("economics", {})
_INTERVENTION_COSTS = _ECON.get("intervention_costs", {})
_FRICTION_COSTS = _ECON.get("friction_costs", {})


POLICY_CANDIDATES = {
    FailureClass.UPI_TIMEOUT: [RecoveryStrategy.RETRY_PAYMENT_LINK],
    FailureClass.BANK_DECLINE: [RecoveryStrategy.RETRY_PAYMENT_LINK, RecoveryStrategy.ALTERNATE_METHOD_LINK],
    FailureClass.PAYMENT_CANCELLED: [RecoveryStrategy.RETRY_PAYMENT_LINK],
    FailureClass.CARD_EXPIRED: [RecoveryStrategy.ALTERNATE_METHOD_LINK],
    FailureClass.INSUFFICIENT_FUNDS: [RecoveryStrategy.ALTERNATE_METHOD_LINK],
    FailureClass.CHECKOUT_ABANDONED: [RecoveryStrategy.RETRY_PAYMENT_LINK],
    FailureClass.RECEIVABLE_OVERDUE: [RecoveryStrategy.COLLECT_RECEIVABLE_LINK],
    FailureClass.SUBSCRIPTION_PENDING: [RecoveryStrategy.REQUEST_MANDATE_UPDATE],
    FailureClass.SUBSCRIPTION_HALTED: [RecoveryStrategy.REQUEST_MANDATE_UPDATE],
    FailureClass.SUBSCRIPTION_FAILED: [RecoveryStrategy.REQUEST_MANDATE_UPDATE],
    FailureClass.GATEWAY_ERROR: [RecoveryStrategy.RETRY_PAYMENT_LINK],
    FailureClass.AUTHENTICATION_FAILED: [RecoveryStrategy.RETRY_PAYMENT_LINK],
    FailureClass.UNKNOWN: [RecoveryStrategy.ESCALATE_TO_HUMAN],
}


@dataclass(frozen=True)
class CandidateScore:
    strategy: RecoveryStrategy
    probability: float
    expected_value: int         # paise
    cost: int                   # paise
    friction_penalty: int       # paise
    score: int                  # paise (NOS)
    model_version: str
    features: dict[str, object]
    rejection_reason: str | None = None


@dataclass(frozen=True)
class DecisionExplanation:
    recommended_action: RecoveryStrategy
    probability: float
    expected_recovery_paise: int
    intervention_cost_paise: int
    friction_penalty_paise: int
    opportunity_score_paise: int
    why_selected: str
    net_ev_formula_version: str = "recoverx-v1"
    why_rejected: dict[str, str] = field(default_factory=dict)
    policy_constraints: list[str] = field(default_factory=list)


def rank_candidates(
    *,
    failure_class: FailureClass,
    amount_paise: int,
    method: str | None,
    retry_count: int,
    risk_type: str,
    fraud_probability: float = 0.0,
    network_health_score: float = 1.0,
    merchant_segment: str = "standard",
) -> list[CandidateScore]:
    """Evaluates and ranks all policy-eligible candidates including explicit NO_ACTION."""
    eligible_strategies = list(POLICY_CANDIDATES.get(failure_class, [RecoveryStrategy.ESCALATE_TO_HUMAN]))
    
    candidate_scores: list[CandidateScore] = []
    
    # 1. Score active intervention candidates
    for strategy in eligible_strategies:
        features = build_features(
            failure_class=failure_class,
            strategy=strategy,
            amount_paise=amount_paise,
            method=method,
            retry_count=retry_count,
            risk_type=risk_type,
            merchant_segment=merchant_segment,
        )
        prediction = predict(features)
        
        cost = _INTERVENTION_COSTS.get(strategy.name, 0)
        friction = _FRICTION_COSTS.get(strategy.name, 0)
        
        # Expected Recovery Value = P(recovery) * (1 - P(fraud)) * Network Health * Amount
        p_success = prediction.probability * (1.0 - fraud_probability) * network_health_score
        expected_value = round(p_success * amount_paise)
        
        # Net Opportunity Score = EV - Intervention Cost - Customer Friction
        opportunity_score = expected_value - cost - friction
        
        candidate_scores.append(
            CandidateScore(
                strategy=strategy,
                probability=prediction.probability,
                expected_value=expected_value,
                cost=cost,
                friction_penalty=friction,
                score=opportunity_score,
                model_version=prediction.model_version,
                features=features,
            )
        )
    
    # 2. Always evaluate explicit NO_ACTION candidate (Zero cost, Zero friction, Zero EV)
    no_action_features = build_features(
        failure_class=failure_class,
        strategy=RecoveryStrategy.NO_ACTION,
        amount_paise=amount_paise,
        method=method,
        retry_count=retry_count,
        risk_type=risk_type,
        merchant_segment=merchant_segment,
    )
    no_action_candidate = CandidateScore(
        strategy=RecoveryStrategy.NO_ACTION,
        probability=0.0,
        expected_value=0,
        cost=0,
        friction_penalty=0,
        score=0,
        model_version="recoverx-policy-v1",
        features=no_action_features,
    )
    candidate_scores.append(no_action_candidate)
    
    # 3. Sort candidates descending by net opportunity score
    ranked = sorted(candidate_scores, key=lambda c: c.score, reverse=True)
    return ranked


def build_decision_explanation(
    ranked_candidates: list[CandidateScore],
    failure_class: FailureClass,
    amount_paise: int,
    retry_count: int,
    is_bounded: bool,
    max_retries: int,
    is_high_value: bool,
    active_promise_id: int | None = None,
) -> DecisionExplanation:
    """Produces a deterministic, transparent explanation for why the selected action won."""
    if not ranked_candidates:
        return DecisionExplanation(
            recommended_action=RecoveryStrategy.NO_ACTION,
            probability=0.0,
            expected_recovery_paise=0,
            intervention_cost_paise=0,
            friction_penalty_paise=0,
            opportunity_score_paise=0,
            why_selected="No candidate available; defaulting to NO_ACTION.",
            why_rejected={},
            policy_constraints=["No eligible recovery candidates defined for this failure class."],
        )
    
    winner = ranked_candidates[0]
    why_rejected: dict[str, str] = {}
    policy_constraints: list[str] = []
    
    if retry_count >= max_retries:
        policy_constraints.append(f"Retry quota exceeded ({retry_count}/{max_retries} attempts).")
    if is_high_value:
        policy_constraints.append(f"Amount Rs. {amount_paise/100:,.2f} exceeds high-value threshold; merchant approval required.")
    if active_promise_id:
        policy_constraints.append(f"Active Promise-to-Pay #{active_promise_id} in effect; automated chasers paused.")
        
    for candidate in ranked_candidates[1:]:
        if candidate.strategy == RecoveryStrategy.NO_ACTION:
            why_rejected[candidate.strategy.value] = f"Active intervention {winner.strategy.value} yields positive Net EV (+Rs. {winner.score/100:,.2f})."
        elif candidate.score <= 0:
            why_rejected[candidate.strategy.value] = f"Negative expected opportunity value (Rs. {candidate.score/100:,.2f} <= Rs. 0.00)."
        else:
            why_rejected[candidate.strategy.value] = (
                f"Lower opportunity score (Rs. {candidate.score/100:,.2f} vs Rs. {winner.score/100:,.2f}) "
                f"due to lower propensity ({candidate.probability:.1%}) or higher friction/cost."
            )
            
    if winner.strategy == RecoveryStrategy.NO_ACTION or winner.score <= 0:
        why_selected = "Do nothing because expected recovery value is lower than intervention cost/friction."
        winner = ranked_candidates[-1] if ranked_candidates[-1].strategy == RecoveryStrategy.NO_ACTION else winner
    else:
        why_selected = (
            f"{winner.strategy.value} selected: recovery probability is {winner.probability:.1%}, "
            f"expected recovery is Rs. {winner.expected_value/100:,.2f} on Rs. {amount_paise/100:,.2f} at risk. "
            f"Net opportunity score is Rs. {winner.score/100:,.2f} "
            f"(after intervention cost Rs. {winner.cost/100:,.2f} and friction penalty Rs. {winner.friction_penalty/100:,.2f})."
        )
        
    return DecisionExplanation(
        recommended_action=winner.strategy,
        probability=winner.probability,
        expected_recovery_paise=winner.expected_value,
        intervention_cost_paise=winner.cost,
        friction_penalty_paise=winner.friction_penalty,
        opportunity_score_paise=winner.score,
        why_selected=why_selected,
        why_rejected=why_rejected,
        policy_constraints=policy_constraints,
    )

