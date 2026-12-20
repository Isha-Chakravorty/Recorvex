from typing import Dict, Any

from fastapi import APIRouter
import yaml
import os

router = APIRouter(prefix="/api/policies", tags=["Policies"])

@router.get("")
def get_policies() -> Dict[str, Any]:
    """Reads config/policy.yaml and returns it as a JSON payload."""
    # Build absolute path to policy.yaml
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    policy_path = os.path.join(base_dir, "config", "policy.yaml")
    
    if not os.path.exists(policy_path):
        return {}
        
    with open(policy_path, "r", encoding="utf-8") as f:
        policy_data = yaml.safe_load(f)
        
    return policy_data
