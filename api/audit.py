from typing import Optional, List, Dict, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc

from database import get_db
from models import AuditLog, RecoveryAction

router = APIRouter(prefix="/api/audit", tags=["Audit"])


@router.get("")
def get_global_audit(
    case_id: Optional[int] = None,
    action: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Lists AuditLog rows across all actions, with support for filtering."""
    query = db.query(AuditLog)
    
    if case_id is not None:
        # Join with RecoveryAction to filter by case_id (event_id)
        query = query.join(RecoveryAction).filter(RecoveryAction.event_id == case_id)
        
    if action is not None:
        # e.g. "EXECUTED", "MERCHANT_APPROVED", "MERCHANT_REJECTED"
        query = query.filter(AuditLog.step == action)
        
    logs = query.order_by(desc(AuditLog.created_at)).offset(offset).limit(limit).all()
    
    results = []
    for log in logs:
        results.append({
            "id": log.id,
            "action_id": log.action_id,
            "step": log.step,
            "reasoning": log.reasoning,
            "api_call": log.api_call,
            "api_response": log.api_response,
            "outcome": log.outcome,
            "error_detail": log.error_detail,
            "created_at": log.created_at.isoformat(),
        })
        
    return {"data": results, "limit": limit, "offset": offset}
