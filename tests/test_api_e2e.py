import pytest
from fastapi.testclient import TestClient
from main import app

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client

def test_api_e2e_flow(client):
    """
    Test the E2E flow: 
    1. Create high-value case -> PENDING_APPROVAL
    2. Inspect decision via decision endpoint
    3. Approve action
    4. Execute action
    5. Check audit logs
    """
    # 1. Create a high-value enterprise case (usually goes to PENDING_APPROVAL)
    payload = {
        "payment_id": "pay_e2e_001",
        "amount_paise": 650000, # 6500 INR -> Enterprise high value
        "payment_method": "card",
        "failure_code": "GATEWAY_ERROR",
        "customer_name": "E2E Enterprise Corp",
        "merchant_segment": "enterprise"
    }
    create_resp = client.post("/api/cases", json=payload)
    assert create_resp.status_code == 200
    create_data = create_resp.json()
    case_id = create_data["case_id"]
    
    # Check that it requires approval
    assert create_data["action_status"] == "PENDING_APPROVAL"
    
    # 2. Inspect decision
    decision_resp = client.get(f"/api/cases/{case_id}/decision")
    assert decision_resp.status_code == 200
    decision_data = decision_resp.json()
    assert decision_data["execution"]["status"] == "PENDING_APPROVAL"
    
    # 3. Approve action
    approve_resp = client.post(
        f"/api/cases/{case_id}/approve",
        headers={"x-actor-id": "admin_01", "x-actor-role": "merchant_admin"},
        json={"reason": "Looks good"}
    )
    print("approve_resp JSON:", approve_resp.json())
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "PENDING"
    
    # 4. Execute action
    exec_resp = client.post(f"/api/cases/{case_id}/execute")
    assert exec_resp.status_code == 200
    exec_data = exec_resp.json()
    assert exec_data["status"] == "SUCCESS"
    assert "new_payment_link" in exec_data
    
    # 5. Check audit logs
    audit_resp = client.get(f"/api/cases/{case_id}")
    assert audit_resp.status_code == 200
    case_detail = audit_resp.json()
    audits = case_detail["audit_history"]
    
    steps = [a["step"] for a in audits]
    assert "MERCHANT_APPROVED" in steps
    assert "EXECUTE_API_SUCCESS" in steps
