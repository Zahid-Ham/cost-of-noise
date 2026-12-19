"""Unit tests verifying Track 2 payment flow, chaos toggles, and over-instrumentation traps."""

from __future__ import annotations

import os

os.environ["DISABLE_OTLP_EXPORT"] = "true"
os.environ["DISABLE_HEARTBEAT"] = "true"

from fastapi.testclient import TestClient

from services.fraud_check.app import app as fraud_app
from services.ledger_service.app import app as ledger_app
from services.payment_gateway import app as pg_module


class _MockAsyncClient:
    """Routes payment-gateway httpx calls in-process to fraud-check and ledger-service."""

    def __init__(self, *args, **kwargs) -> None:
        self._fraud = TestClient(fraud_app)
        self._ledger = TestClient(ledger_app)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url: str, json: dict, **kwargs):
        if "/fraud/score" in url:
            return self._fraud.post("/fraud/score", json=json)
        if "/ledger/record" in url:
            return self._ledger.post("/ledger/record", json=json)
        raise AssertionError(f"Unexpected URL: {url}")


def test_happy_payment_and_high_cardinality_metrics(monkeypatch) -> None:
    monkeypatch.setattr(pg_module.httpx, "AsyncClient", _MockAsyncClient)
    client = TestClient(pg_module.app)

    client.post("/admin/fault", json={"mode": "normal"})
    resp = client.post(
        "/pay",
        json={
            "user_id": "usr_99991",
            "amount_inr": 1250.0,
            "corridor": "upi_collect",
            "merchant_tier": "retail",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["charged_inr"] == 1250.0
    assert body["settled_inr"] == 1250.0

    metrics_text = client.get("/metrics").text
    assert "fintech_http_requests_total{" in metrics_text
    assert "fintech_payment_volume_inr_total{" in metrics_text
    assert 'corridor="upi_collect"' in metrics_text
    assert 'merchant_tier="retail"' in metrics_text
    for forbidden in ("user_id=", "tx_id=", "request_id=", "instance_ip="):
        assert forbidden not in metrics_text


def test_silent_mismatch_fault_mode(monkeypatch) -> None:
    monkeypatch.setattr(pg_module.httpx, "AsyncClient", _MockAsyncClient)
    client = TestClient(pg_module.app)

    res_mode = client.post("/admin/fault", json={"mode": "silent_mismatch"})
    assert res_mode.status_code == 200

    resp = client.post("/pay", json={"user_id": "usr_88881", "amount_inr": 5000.0})
    assert resp.status_code == 200
    data = resp.json()
    assert data["charged_inr"] == 5000.0
    assert data["settled_inr"] == 500.0

    metrics_text = client.get("/metrics").text
    assert "fintech_silent_settlement_mismatch_total" in metrics_text
    client.post("/admin/fault", json={"mode": "normal"})


def test_invalid_fault_mode_rejected() -> None:
    client = TestClient(pg_module.app)
    resp = client.post("/admin/fault", json={"mode": "nonexistent"})
    assert resp.status_code == 400
