from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def post(message: str):
    return client.post(
        "/sort-ticket",
        json={
            "ticket_id": "T-001",
            "channel": "app",
            "locale": "en",
            "message": message,
        },
    )


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_wrong_transfer_sample():
    data = post("I sent 3000 to wrong number").json()
    assert data["ticket_id"] == "T-001"
    assert data["case_type"] == "wrong_transfer"
    assert data["severity"] == "high"
    assert data["department"] == "dispute_resolution"
    assert data["human_review_required"] is False


def test_payment_failed_sample():
    data = post("Payment failed but balance deducted").json()
    assert data["case_type"] == "payment_failed"
    assert data["severity"] == "high"
    assert data["department"] == "payments_ops"


def test_phishing_sample():
    data = post("Someone called asking my OTP, is that bKash?").json()
    assert data["case_type"] == "phishing_or_social_engineering"
    assert data["severity"] == "critical"
    assert data["department"] == "fraud_risk"
    assert data["human_review_required"] is True
    assert "share" not in data["agent_summary"].lower()


def test_refund_sample():
    data = post("Please refund my last transaction, I changed my mind").json()
    assert data["case_type"] == "refund_request"
    assert data["severity"] == "low"
    assert data["department"] == "customer_support"


def test_other_sample():
    data = post("App crashed when I opened it").json()
    assert data["case_type"] == "other"
    assert data["severity"] == "low"
    assert data["department"] == "customer_support"
