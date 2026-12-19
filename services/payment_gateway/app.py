"""Payment Gateway microservice (port 8011) with triggerable fintech faults."""

from __future__ import annotations

import asyncio
import os
import random
import time
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from opentelemetry import trace
from pydantic import BaseModel, Field

from services.common.telemetry import (
    FINTECH_ACTIVE_FAULT_GAUGE,
    FINTECH_SILENT_MISMATCH_TOTAL,
    emit_noisy_request_logs,
    record_high_cardinality_metric,
    setup_telemetry,
    start_debug_heartbeat,
)

SERVICE_NAME = "payment-gateway"
FRAUD_URL = os.getenv("FRAUD_SERVICE_URL", "http://fraud-check:8013")
LEDGER_URL = os.getenv("LEDGER_SERVICE_URL", "http://ledger-service:8012")
VALID_MODES = ("normal", "gateway_503", "slow_settlement", "silent_mismatch", "fraud_timeout")

fault_state: dict[str, str] = {"mode": os.getenv("INITIAL_FAULT_MODE", "normal")}
tracer = trace.get_tracer(SERVICE_NAME)


class PayRequest(BaseModel):
    user_id: str
    amount_inr: float = Field(gt=0)
    corridor: str = "upi_collect"
    merchant_tier: str = "retail"
    customer_email: str = "user@example.in"
    card_last4: str = "4242"


class FaultModeRequest(BaseModel):
    mode: str


@asynccontextmanager
async def lifespan(_: FastAPI):
    start_debug_heartbeat(log, SERVICE_NAME, interval_s=float(os.getenv("HEARTBEAT_INTERVAL_S", "2.0")))
    for m in VALID_MODES:
        FINTECH_ACTIVE_FAULT_GAUGE.labels(service=SERVICE_NAME, mode=m).set(
            1 if fault_state["mode"] == m else 0
        )
    yield


app = FastAPI(title="Fintech Payment Gateway", version="1.0.0", lifespan=lifespan)
log = setup_telemetry(app, SERVICE_NAME)


@app.get("/health")
def health() -> dict[str, str]:
    # Intentionally logs on every probe so Alloy log/trace filtering has real noise to drop.
    log.debug("health_probe status=ok endpoint=/health service=%s", SERVICE_NAME)
    return {"status": "ok", "service": SERVICE_NAME, "mode": fault_state["mode"]}


@app.post("/admin/fault")
def set_fault_mode(body: FaultModeRequest) -> dict[str, str]:
    if body.mode not in VALID_MODES:
        raise HTTPException(status_code=400, detail=f"mode must be one of {VALID_MODES}")
    fault_state["mode"] = body.mode
    for m in VALID_MODES:
        FINTECH_ACTIVE_FAULT_GAUGE.labels(service=SERVICE_NAME, mode=m).set(1 if m == body.mode else 0)
    log.warning("fault_mode_changed service=%s mode=%s", SERVICE_NAME, body.mode)
    return {"service": SERVICE_NAME, "mode": fault_state["mode"]}


@app.post("/pay")
async def process_payment(req: PayRequest) -> dict[str, object]:
    t0 = time.perf_counter()
    tx_id = f"tx_{uuid.uuid4().hex[:12]}"
    req_id = f"req_{uuid.uuid4().hex[:10]}"
    mode = fault_state["mode"]
    status_code = 200

    with tracer.start_as_current_span("payment.authorize") as span:
        span.set_attribute("fintech.tx_id", tx_id)
        span.set_attribute("fintech.corridor", req.corridor)
        span.set_attribute("fintech.amount_inr", req.amount_inr)
        span.set_attribute("fintech.fault_mode", mode)

        emit_noisy_request_logs(
            log,
            tx_id=tx_id,
            user_id=req.user_id,
            customer_email=req.customer_email,
            card_last4=req.card_last4,
            payload=req.model_dump(),
        )

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                fraud_resp = await client.post(
                    f"{FRAUD_URL}/fraud/score",
                    json={
                        "tx_id": tx_id,
                        "user_id": req.user_id,
                        "amount_inr": req.amount_inr,
                        "simulate_timeout": mode == "fraud_timeout",
                    },
                )
                if fraud_resp.status_code >= 500:
                    status_code = 502
                    raise HTTPException(status_code=502, detail="fraud check unavailable")

                fraud_data = fraud_resp.json()
                span.set_attribute("fintech.risk_score", fraud_data.get("risk_score", 0))

                if mode == "gateway_503" and random.random() < 0.65:
                    status_code = 503
                    span.set_attribute("error", True)
                    log.error(
                        "payment_gateway_rejected tx_id=%s amount_inr=%.2f reason=upstream_bank_503",
                        tx_id,
                        req.amount_inr,
                    )
                    raise HTTPException(status_code=503, detail="acquiring bank unavailable")

                if mode == "slow_settlement":
                    delay = random.uniform(1.0, 2.2)
                    span.set_attribute("fintech.settlement_delay_s", round(delay, 3))
                    await asyncio.sleep(delay)

                settled_amount = req.amount_inr
                if mode == "silent_mismatch":
                    # Trap: HTTP returns 200 OK while ledger posts 10x less or drops decimal precision.
                    settled_amount = round(req.amount_inr * 0.1, 2)
                    span.set_attribute("fintech.silent_mismatch", True)
                    span.set_attribute("fintech.charged_inr", req.amount_inr)
                    span.set_attribute("fintech.settled_inr", settled_amount)
                    FINTECH_SILENT_MISMATCH_TOTAL.labels(
                        service=SERVICE_NAME, corridor=req.corridor
                    ).inc()
                    log.error(
                        "SILENT_SETTLEMENT_MISMATCH tx_id=%s charged_inr=%.2f settled_inr=%.2f status=200",
                        tx_id,
                        req.amount_inr,
                        settled_amount,
                    )

                ledger_resp = await client.post(
                    f"{LEDGER_URL}/ledger/record",
                    json={
                        "tx_id": tx_id,
                        "user_id": req.user_id,
                        "charged_inr": req.amount_inr,
                        "settled_inr": settled_amount,
                        "corridor": req.corridor,
                    },
                )
                if ledger_resp.status_code >= 500:
                    status_code = 503
                    raise HTTPException(status_code=503, detail="ledger post failed")

                log.info(
                    "payment_completed tx_id=%s corridor=%s charged_inr=%.2f settled_inr=%.2f",
                    tx_id,
                    req.corridor,
                    req.amount_inr,
                    settled_amount,
                )
                return {
                    "status": "SUCCESS",
                    "tx_id": tx_id,
                    "charged_inr": req.amount_inr,
                    "settled_inr": settled_amount,
                    "corridor": req.corridor,
                }
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            status_code = 504
            span.set_attribute("error", True)
            log.error("downstream_http_error tx_id=%s error=%s", tx_id, type(exc).__name__)
            raise HTTPException(status_code=504, detail=f"downstream error: {type(exc).__name__}")
        finally:
            record_high_cardinality_metric(
                service=SERVICE_NAME,
                endpoint="/pay",
                status_code=status_code,
                user_id=req.user_id,
                tx_id=tx_id,
                request_id=req_id,
                duration_s=time.perf_counter() - t0,
                amount_inr=req.amount_inr,
                merchant_tier=req.merchant_tier,
                corridor=req.corridor,
            )
