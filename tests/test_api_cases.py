import pytest
from fastapi.testclient import TestClient
from main import app

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client

def test_create_case(client):
    payload = {
        "payment_id": "pay_test_api_001",
        "amount_paise": 150000,
        "payment_method": "upi",
        "failure_code": "UPI_TIMEOUT",
        "customer_name": "API Test Customer"
    }
    
    response = client.post("/api/cases", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["payment_id"] == "pay_test_api_001"
    assert data["action_status"] in ["PENDING", "SUCCESS", "SKIPPED"]
    assert "case_id" in data


def test_get_cases(client):
    # Insert case first
    payload = {
        "payment_id": "pay_test_api_002",
        "amount_paise": 200000,
        "payment_method": "card",
        "failure_code": "GATEWAY_ERROR",
        "customer_name": "API Test Customer 2"
    }
    client.post("/api/cases", json=payload)
    
    response = client.get("/api/cases")
    assert response.status_code == 200
    data = response.json()
    assert len(data["data"]) >= 1
    # Note: Not necessarily data["data"][0] if order varies, but desc(created_at) should put it near top
    assert any(c["payment_id"] == "pay_test_api_002" for c in data["data"])
    

def test_execute_case_idempotency(client):
    payload = {
        "payment_id": "pay_test_exec_001",
        "amount_paise": 150000,
        "payment_method": "upi",
        "failure_code": "GATEWAY_ERROR",
        "customer_name": "Exec Test Customer"
    }
    create_resp = client.post("/api/cases", json=payload)
    case_id = create_resp.json()["case_id"]
    
    # Try to execute
    exec_resp = client.post(f"/api/cases/{case_id}/execute")
    print("exec_resp JSON:", exec_resp.json())
    assert exec_resp.status_code == 200
    exec_data = exec_resp.json()
    if exec_data.get("message") == "Action has already been executed":
        assert exec_data["status"] in ["SUCCESS", "EXECUTING", "RECOVERED", "SKIPPED"]
        
    # Execute again
    exec_resp_2 = client.post(f"/api/cases/{case_id}/execute")
    assert exec_resp_2.status_code == 200
    assert exec_resp_2.json().get("message") == "Action has already been executed"
