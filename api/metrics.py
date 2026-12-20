from datetime import datetime, timezone
from typing import Dict, Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, case

from database import get_db
from models import PaymentEvent, RecoveryAction, ActionStatus
from agent.degradation import global_degradation_detector
from config import settings

router = APIRouter(prefix="/api", tags=["Metrics & Health"])


@router.get("/metrics")
def get_metrics(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Returns aggregated KPIs and metrics."""
    total_failures = db.query(PaymentEvent).count()
    revenue_at_risk_paise = db.query(func.sum(PaymentEvent.amount)).scalar() or 0
    
    # Recovered metrics
    recovered_actions_count = (
        db.query(RecoveryAction)
        .filter(RecoveryAction.status == ActionStatus.RECOVERED)
        .count()
    )
    revenue_recovered_paise = (
        db.query(func.sum(PaymentEvent.amount))
        .join(RecoveryAction)
        .filter(RecoveryAction.status == ActionStatus.RECOVERED)
        .scalar() or 0
    )
    
    recovery_rate = 0.0
    if total_failures > 0:
        recovery_rate = round((recovered_actions_count / total_failures) * 100, 2)
        
    # Automation metrics: Actions that did not require human approval
    automated_actions = (
        db.query(RecoveryAction)
        .filter(
            RecoveryAction.status.in_([ActionStatus.SUCCESS, ActionStatus.RECOVERED]),
            RecoveryAction.approved_by == None
        )
        .count()
    )
    
    total_actions = db.query(RecoveryAction).count()
    automation_rate = 0.0
    if total_actions > 0:
        automation_rate = round((automated_actions / total_actions) * 100, 2)
        
    return {
        "revenue_at_risk_paise": revenue_at_risk_paise,
        "revenue_recovered_paise": revenue_recovered_paise,
        "net_value_protected_paise": revenue_recovered_paise, # For now, value protected is recovered amount
        "recovery_rate": recovery_rate,
        "automation_rate": automation_rate,
        "total_cases": total_failures,
        "recovered_cases": recovered_actions_count,
        "currency": "INR"
    }


@router.get("/network-health")
def get_network_health(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Returns real-time payment network health and degradation detector state."""
    # Query recent 100 events to evaluate degradation
    recent_events = (
        db.query(PaymentEvent)
        .order_by(PaymentEvent.created_at.desc())
        .limit(100)
        .all()
    )
    
    event_dicts = []
    for e in recent_events:
        act = db.query(RecoveryAction).filter(RecoveryAction.event_id == e.id).first()
        event_dicts.append({
            "method": e.method,
            "status": "recovered" if act and act.status == ActionStatus.RECOVERED else "failed",
            "failure_class": act.failure_class.value if act and act.failure_class else None,
        })

    reports = global_degradation_detector.evaluate_event_stream(event_dicts)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "evaluated_window_events": len(recent_events),
        "methods": {
            k: {
                "method": v.method,
                "baseline_success_rate": v.baseline_success_rate,
                "current_success_rate": v.current_success_rate,
                "degradation_magnitude": v.degradation_magnitude,
                "is_degraded": v.is_degraded,
                "severity": v.severity,
                "affected_failure_classes": v.affected_failure_classes,
                "root_cause_hypothesis": v.root_cause_hypothesis,
                "recommended_action": v.recommended_action.value,
                "suppress_immediate_retry": v.suppress_immediate_retry,
                "explanation": v.explanation,
            }
            for k, v in reports.items()
        },
    }
