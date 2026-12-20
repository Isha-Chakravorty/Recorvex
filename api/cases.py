import json
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc

from database import get_db
from models import PaymentEvent, RecoveryAction, ActionStatus, RecoveryStrategy, AuditLog
from agent.pipeline import run_recovery_pipeline
from agent.executor import execute_recovery, log_audit_step
from config import settings

router = APIRouter(prefix="/api/cases", tags=["Cases"])

class CaseCreateRequest(BaseModel):
    payment_id: str = Field(..., description="Unique payment identifier")
    amount_paise: int = Field(..., gt=0, description="Amount in paise (positive integer)")
    payment_method: str = Field(..., description="E.g., upi, card, netbanking")
    failure_code: str = Field(..., description="Razorpay error code or logical failure class")
    failure_reason: Optional[str] = Field(None, description="Detailed failure reason")
    customer_id: Optional[str] = None
    customer_name: Optional[str] = "Demo Customer"
    merchant_segment: Optional[str] = "standard"


class CaseApprovalRequest(BaseModel):
    reason: str = Field(default="Merchant approved recovery action", min_length=3, max_length=300)


class CaseRejectionRequest(BaseModel):
    reason: str = Field(default="Merchant rejected recovery action", min_length=3, max_length=300)


@router.post("")
def create_case(payload: CaseCreateRequest, db: Session = Depends(get_db)):
    """Accepts a synthetic/demo failed-payment case and runs the recovery pipeline."""
    # Check if payment_id already exists to prevent duplicate ingestion in demo
    existing = db.query(PaymentEvent).filter(PaymentEvent.payment_id == payload.payment_id).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Case for payment_id {payload.payment_id} already exists")

    event = PaymentEvent(
        payment_id=payload.payment_id,
        amount=payload.amount_paise,
        currency="INR",
        method=payload.payment_method,
        status="at_risk",
        risk_type="PAYMENT_FAILURE",
        source_reference=payload.payment_id,
        error_code=payload.failure_code,
        error_reason=payload.failure_reason or payload.failure_code,
        error_description="Synthetic case created via API",
        customer_name=payload.customer_name,
        merchant_segment=payload.merchant_segment,
        webhook_event_id=f"api_case_{uuid.uuid4().hex}",
        raw_payload=json.dumps(payload.dict()),
        created_at=datetime.now(timezone.utc),
    )
    db.add(event)
    db.commit()
    db.refresh(event)

    action = run_recovery_pipeline(
        db=db,
        event=event,
    )

    return {
        "case_id": event.id,
        "payment_id": event.payment_id,
        "failure_class": action.failure_class.value if action.failure_class else None,
        "recovery_probability": action.recovery_confidence,
        "fraud_probability": action.fraud_probability,
        "network_health_score": 1.0,  # Based on phase 3A static value
        "net_opportunity_score": action.net_opportunity_score,
        "recommended_action": action.strategy.value if action.strategy else None,
        "policy_status": "bounded" if action.is_bounded else "allowed",
        "compliance_status": "passed" if action.compliance_checks_passed else "failed",
        "action_status": action.status.value,
        "rationale": action.rationale,
    }


@router.get("")
def list_cases(
    status: Optional[str] = None,
    failure_class: Optional[str] = None,
    recommended_action: Optional[str] = None,
    risk_level: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    """List recovery cases with basic filtering."""
    query = db.query(PaymentEvent).join(RecoveryAction, RecoveryAction.event_id == PaymentEvent.id)

    if status:
        query = query.filter(RecoveryAction.status == status)
    if failure_class:
        query = query.filter(RecoveryAction.failure_class == failure_class)
    if recommended_action:
        query = query.filter(RecoveryAction.strategy == recommended_action)
    if risk_level:
        # Map risk level to fraud probability ranges
        if risk_level.upper() == "CRITICAL":
            query = query.filter(RecoveryAction.fraud_probability >= 0.60)
        elif risk_level.upper() == "HIGH":
            query = query.filter(RecoveryAction.fraud_probability >= 0.40, RecoveryAction.fraud_probability < 0.60)
        elif risk_level.upper() == "MEDIUM":
            query = query.filter(RecoveryAction.fraud_probability >= 0.20, RecoveryAction.fraud_probability < 0.40)
        elif risk_level.upper() == "LOW":
            query = query.filter(RecoveryAction.fraud_probability < 0.20)

    events = query.order_by(desc(PaymentEvent.created_at)).offset(offset).limit(limit).all()

    results = []
    for e in events:
        action = db.query(RecoveryAction).filter(RecoveryAction.event_id == e.id).order_by(desc(RecoveryAction.created_at)).first()
        results.append({
            "case_id": e.id,
            "payment_id": e.payment_id,
            "amount_paise": e.amount,
            "method": e.method,
            "customer_name": e.customer_name,
            "created_at": e.created_at.isoformat(),
            "failure_class": action.failure_class.value if action else None,
            "status": action.status.value if action else None,
            "recommended_action": action.strategy.value if action else None,
            "fraud_probability": action.fraud_probability if action else None,
        })
    return {"data": results, "limit": limit, "offset": offset}


@router.get("/{case_id}")
def get_case_detail(case_id: int, db: Session = Depends(get_db)):
    """Fetch complete case details, including execution and audit history."""
    event = db.get(PaymentEvent, case_id)
    if not event:
        raise HTTPException(status_code=404, detail="Case not found")

    action = db.query(RecoveryAction).filter(RecoveryAction.event_id == event.id).order_by(desc(RecoveryAction.created_at)).first()
    if not action:
        raise HTTPException(status_code=404, detail="Recovery action not found for case")

    audits = db.query(AuditLog).filter(AuditLog.action_id == action.id).order_by(AuditLog.created_at.asc()).all()

    decision_factors = {}
    if action.decision_factors:
        try:
            decision_factors = json.loads(action.decision_factors)
        except json.JSONDecodeError:
            pass

    return {
        "case_id": event.id,
        "payment_info": {
            "payment_id": event.payment_id,
            "order_id": event.order_id,
            "amount_paise": event.amount,
            "currency": event.currency,
            "method": event.method,
            "status": event.status,
            "risk_type": event.risk_type,
            "created_at": event.created_at.isoformat(),
        },
        "customer_info": {
            "name": event.customer_name,
            "email": "[REDACTED_EMAIL]" if event.customer_email else None,
            "contact": "[REDACTED_PHONE]" if event.customer_contact else None,
            "segment": event.merchant_segment,
        },
        "failure_info": {
            "error_code": event.error_code,
            "error_reason": event.error_reason,
            "error_description": event.error_description,
            "failure_class": action.failure_class.value,
        },
        "signals": {
            "recovery_probability": action.recovery_confidence,
            "fraud_probability": action.fraud_probability,
            "network_health_score": 1.0, 
        },
        "decision": {
            "strategy": action.strategy.value,
            "status": action.status.value,
            "rationale": action.rationale,
            "is_bounded": action.is_bounded,
            "compliance_checks_passed": action.compliance_checks_passed,
            "net_opportunity_score_paise": action.net_opportunity_score,
            "factors": decision_factors,
            "new_payment_link_url": action.new_payment_link_url,
        },
        "candidates": [
            {
                "action": c.get("strategy"),
                "net_opportunity_score_paise": c.get("net_opportunity_score_paise"),
                "expected_recovery_value_paise": c.get("expected_recovery_value_paise"),
                "cost_paise": c.get("intervention_cost_paise"),
                "friction_paise": c.get("friction_penalty_paise"),
                "eligible": c.get("selected", False),
                "reason": decision_factors.get("why_selected") if c.get("selected") else decision_factors.get("why_rejected", "Not the best candidate")
            }
            for c in (json.loads(action.candidate_scores) if action.candidate_scores else [])
        ],
        "ai_diagnosis": {
            "root_cause": action.llm_root_cause,
            "confidence": action.llm_diagnosis_confidence,
            "reasoning": action.ai_advice,
            "source": action.ai_advice_source,
            "path": action.diagnosis_path,
        },
        "audit_history": [
            {
                "step": a.step,
                "reasoning": a.reasoning,
                "outcome": a.outcome,
                "created_at": a.created_at.isoformat()
            } for a in audits
        ]
    }


@router.get("/{case_id}/decision")
def get_decision_inspector(case_id: int, db: Session = Depends(get_db)):
    """Endpoint specifically for the Decision Inspector UI."""
    event = db.get(PaymentEvent, case_id)
    if not event:
        raise HTTPException(status_code=404, detail="Case not found")

    action = db.query(RecoveryAction).filter(RecoveryAction.event_id == event.id).order_by(desc(RecoveryAction.created_at)).first()
    if not action:
        raise HTTPException(status_code=404, detail="Recovery action not found for case")
        
    candidates = []
    if action.candidate_scores:
        try:
            candidates = json.loads(action.candidate_scores)
        except json.JSONDecodeError:
            pass
            
    decision_factors = {}
    if action.decision_factors:
        try:
            decision_factors = json.loads(action.decision_factors)
        except json.JSONDecodeError:
            pass

    structured_candidates = []
    for c in candidates:
        structured_candidates.append({
            "action": c.get("strategy"),
            "net_opportunity_score_paise": c.get("net_opportunity_score_paise"),
            "expected_recovery_value_paise": c.get("expected_recovery_value_paise"),
            "cost_paise": c.get("intervention_cost_paise"),
            "friction_paise": c.get("friction_penalty_paise"),
            "eligible": c.get("selected", False), 
            "reason": decision_factors.get("why_selected") if c.get("selected") else decision_factors.get("why_rejected", "Not the best candidate")
        })

    return {
        "payment": {
            "amount_paise": event.amount,
            "method": event.method,
        },
        "failure": {
            "class": action.failure_class.value,
            "reason": event.error_reason,
        },
        "signals": {
            "recovery_probability": action.recovery_confidence,
            "fraud_probability": action.fraud_probability,
            "network_health": 1.0,
        },
        "selected_action": action.strategy.value,
        "reason": decision_factors.get("why_selected", action.rationale),
        "candidates": structured_candidates,
        "policy_checks": {
            "is_bounded": action.is_bounded,
            "max_retries_allowed": action.max_retries_allowed,
        },
        "compliance_checks": {
            "passed": action.compliance_checks_passed
        },
        "ai_diagnosis": {
            "root_cause": action.llm_root_cause,
            "confidence": action.llm_diagnosis_confidence,
            "reasoning": action.ai_advice,
            "source": action.ai_advice_source,
            "path": action.diagnosis_path,
        },
        "execution": {
            "status": action.status.value,
            "link": action.new_payment_link_url
        }
    }


def _get_demo_actor(x_actor_id: str, x_actor_role: str):
    actor_id = x_actor_id or "demo-merchant-admin"
    actor_role = x_actor_role or "merchant_admin"
    if actor_role not in {"merchant_admin", "finance_admin"}:
        raise HTTPException(status_code=403, detail="A merchant_admin or finance_admin actor is required")
    return actor_id, actor_role


@router.post("/{case_id}/approve")
def approve_case(
    case_id: int,
    payload: CaseApprovalRequest = CaseApprovalRequest(),
    x_actor_id: str = Header(default=None),
    x_actor_role: str = Header(default=None),
    db: Session = Depends(get_db)
):
    """Approve a case that is PENDING_APPROVAL. Execution is NOT triggered here, it must be explicitly called via /execute."""
    event = db.get(PaymentEvent, case_id)
    if not event:
        raise HTTPException(status_code=404, detail="Case not found")

    action = db.query(RecoveryAction).filter(RecoveryAction.event_id == event.id).order_by(desc(RecoveryAction.created_at)).first()
    if not action:
        raise HTTPException(status_code=404, detail="Recovery action not found")

    if action.status != ActionStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=409, detail=f"Action is {action.status.value}, not awaiting approval")

    # Hard safety check: Cannot bypass compliance or policy
    if not action.compliance_checks_passed:
        raise HTTPException(status_code=409, detail="Cannot approve: compliance checks failed")
    if action.is_bounded:
        raise HTTPException(status_code=409, detail="Cannot approve: action is bounded by policy (e.g., max retries)")

    actor_id, actor_role = _get_demo_actor(x_actor_id, x_actor_role)

    action.status = ActionStatus.PENDING
    action.approved_by = actor_id
    action.approved_role = actor_role
    action.approved_at = datetime.now(timezone.utc)
    action.approval_reason = payload.reason
    db.commit()

    log_audit_step(
        db=db,
        action_id=action.id,
        step="MERCHANT_APPROVED",
        reasoning=f"{actor_role} {actor_id} explicitly approved this high-value recovery action: {payload.reason}",
        outcome="SUCCESS",
    )
    return {"status": action.status.value, "case_id": event.id, "action_id": action.id}


@router.post("/{case_id}/reject")
def reject_case(
    case_id: int,
    payload: CaseRejectionRequest = CaseRejectionRequest(),
    x_actor_id: str = Header(default=None),
    x_actor_role: str = Header(default=None),
    db: Session = Depends(get_db)
):
    """Reject a case that is PENDING_APPROVAL."""
    event = db.get(PaymentEvent, case_id)
    if not event:
        raise HTTPException(status_code=404, detail="Case not found")

    action = db.query(RecoveryAction).filter(RecoveryAction.event_id == event.id).order_by(desc(RecoveryAction.created_at)).first()
    if not action:
        raise HTTPException(status_code=404, detail="Recovery action not found")

    if action.status != ActionStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=409, detail=f"Action is {action.status.value}, not awaiting approval")

    actor_id, actor_role = _get_demo_actor(x_actor_id, x_actor_role)

    action.status = ActionStatus.SKIPPED
    action.approved_by = actor_id
    action.approved_role = actor_role
    action.approved_at = datetime.now(timezone.utc)
    action.approval_reason = f"REJECTED: {payload.reason}"
    db.commit()

    log_audit_step(
        db=db,
        action_id=action.id,
        step="MERCHANT_REJECTED",
        reasoning=f"{actor_role} {actor_id} declined recovery action: {payload.reason}. Action cancelled.",
        outcome="REJECTED",
    )
    return {"status": action.status.value, "case_id": event.id, "action_id": action.id}


@router.post("/{case_id}/execute")
def execute_case(case_id: int, db: Session = Depends(get_db)):
    """
    Idempotent execution endpoint. 
    Verifies eligibility, safety, and compliance before executing via the existing executor.
    """
    event = db.get(PaymentEvent, case_id)
    if not event:
        raise HTTPException(status_code=404, detail="Case not found")

    action = db.query(RecoveryAction).filter(RecoveryAction.event_id == event.id).order_by(desc(RecoveryAction.created_at)).first()
    if not action:
        raise HTTPException(status_code=404, detail="Recovery action not found")

    # Idempotency check
    if action.status in {ActionStatus.EXECUTING, ActionStatus.SUCCESS, ActionStatus.RECOVERED}:
        return {"status": action.status.value, "message": "Action has already been executed", "case_id": event.id}

    if action.status == ActionStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=409, detail="Cannot execute: action requires merchant approval first")

    if action.status != ActionStatus.PENDING:
        raise HTTPException(status_code=409, detail=f"Cannot execute: action is in {action.status.value} state")

    # Hard safety check overrides
    if not getattr(action, "compliance_checks_passed", True):
        raise HTTPException(status_code=409, detail="Execution blocked: Compliance checks failed")

    if action.is_bounded:
        raise HTTPException(status_code=409, detail="Execution blocked: Action bounded by policy")

    if action.strategy == RecoveryStrategy.NO_ACTION:
        raise HTTPException(status_code=409, detail="Execution blocked: Strategy is NO_ACTION")

    # Re-verify Fraud threshold against policy (as a secondary failsafe)
    if action.fraud_probability >= settings.FRAUD_BLOCK_THRESHOLD:
        raise HTTPException(status_code=409, detail="Execution blocked: Fraud probability exceeds block threshold")

    # Execute
    execute_recovery(db, action, event)
    db.refresh(action)

    return {
        "status": action.status.value,
        "case_id": event.id,
        "action_id": action.id,
        "new_payment_link": action.new_payment_link_url
    }
