"""Shared telemetry helpers with intentional Track 2 over-instrumentation traps."""

from __future__ import annotations

import logging
import os
import socket
import threading
import time
from typing import Any

from fastapi import FastAPI, Response
from opentelemetry import trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

# Bounded RED & business metrics (unbounded user_id, tx_id, request_id, instance_ip removed)
FINTECH_REQUESTS_TOTAL = Counter(
    "fintech_http_requests_total",
    "Total HTTP requests across fintech services",
    ["service", "endpoint", "status_code"],
)

FINTECH_PAYMENT_VOLUME_INR = Counter(
    "fintech_payment_volume_inr_total",
    "Payment volume in INR by service, status, corridor, and merchant_tier",
    ["service", "status", "corridor", "merchant_tier"],
)

FINTECH_HIGH_VALUE_PAYMENTS = Counter(
    "fintech_high_value_payments_total",
    "High-value INR payment attempts (>= 5000 INR) by service, status, and corridor",
    ["service", "status", "corridor"],
)

FINTECH_REQUEST_DURATION_SECONDS = Histogram(
    "fintech_request_duration_seconds",
    "Request duration in seconds",
    ["service", "endpoint", "status"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

FINTECH_SILENT_MISMATCH_TOTAL = Counter(
    "fintech_silent_settlement_mismatch_total",
    "Silent HTTP 200 settlement mismatches between charged amount and ledger amount",
    ["service", "corridor"],
)

FINTECH_ACTIVE_FAULT_GAUGE = Gauge(
    "fintech_active_fault_mode",
    "Current chaos fault mode flag (1 when active)",
    ["service", "mode"],
)

_HTTPX_INSTRUMENTED = False


class _TraceJsonFilter(logging.Filter):
    """Attach trace_id and span_id to every Python log record."""

    def __init__(self, service_name: str) -> None:
        super().__init__()
        self._service_name = service_name

    def filter(self, record: logging.LogRecord) -> bool:
        span = trace.get_current_span()
        ctx = span.get_span_context() if span else None
        if ctx and ctx.is_valid:
            record.trace_id = f"{ctx.trace_id:032x}"
            record.span_id = f"{ctx.span_id:016x}"
        else:
            record.trace_id = "0" * 32
            record.span_id = "0" * 16
        record.service_name = self._service_name
        return True


def setup_telemetry(app: FastAPI, service_name: str) -> logging.Logger:
    """Configure OTel tracing, OTLP logs, and Prometheus /metrics for a service."""
    global _HTTPX_INSTRUMENTED

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://alloy:4317")
    resource = Resource.create({"service.name": service_name, "deployment.environment": "fintech-prod"})

    tracer_provider = TracerProvider(resource=resource)
    if os.getenv("DISABLE_OTLP_EXPORT", "false").lower() != "true":
        tracer_provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
        )
    trace.set_tracer_provider(tracer_provider)

    logger_provider = LoggerProvider(resource=resource)
    if os.getenv("DISABLE_OTLP_EXPORT", "false").lower() != "true":
        logger_provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(endpoint=endpoint, insecure=True))
        )
    set_logger_provider(logger_provider)

    logger = logging.getLogger(service_name)
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.DEBUG)
    stream_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s service=%(service_name)s "
            "trace_id=%(trace_id)s span_id=%(span_id)s %(message)s"
        )
    )
    stream_handler.addFilter(_TraceJsonFilter(service_name))
    logger.addHandler(stream_handler)

    otel_handler = LoggingHandler(level=logging.DEBUG, logger_provider=logger_provider)
    otel_handler.addFilter(_TraceJsonFilter(service_name))
    logger.addHandler(otel_handler)
    logger.propagate = False

    FastAPIInstrumentor.instrument_app(app)
    if not _HTTPX_INSTRUMENTED:
        HTTPXClientInstrumentor().instrument()
        _HTTPX_INSTRUMENTED = True

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return logger


def start_debug_heartbeat(logger: logging.Logger, service_name: str, interval_s: float = 2.0) -> None:
    """Trap 2: Emit noisy repetitive DEBUG heartbeats that inflate log ingestion volume."""
    if os.getenv("DISABLE_HEARTBEAT", "false").lower() == "true":
        return

    host_ip = socket.gethostbyname(socket.gethostname())

    def _loop() -> None:
        tick = 0
        while True:
            tick += 1
            logger.debug(
                "heartbeat_ok service=%s pod_ip=%s tick=%d pool_idle=12 pool_busy=1 "
                "gc_gen0=14 verbose_payload=routine_keepalive_check_passed",
                service_name,
                host_ip,
                tick,
            )
            time.sleep(interval_s)

    thread = threading.Thread(target=_loop, daemon=True, name=f"{service_name}-heartbeat")
    thread.start()


def record_high_cardinality_metric(
    *,
    service: str,
    endpoint: str,
    status_code: int,
    user_id: str,
    tx_id: str,
    request_id: str,
    duration_s: float,
    amount_inr: float = 0.0,
    merchant_tier: str = "standard",
    corridor: str = "unknown",
) -> None:
    """Record bounded RED and business metrics (unbounded identifiers are excluded)."""
    _ = (user_id, tx_id, request_id)
    FINTECH_REQUESTS_TOTAL.labels(
        service=service,
        endpoint=endpoint,
        status_code=str(status_code),
    ).inc()

    status_bucket = "error" if status_code >= 500 else ("client_err" if status_code >= 400 else "ok")
    FINTECH_REQUEST_DURATION_SECONDS.labels(
        service=service,
        endpoint=endpoint,
        status=status_bucket,
    ).observe(duration_s)

    if amount_inr > 0:
        FINTECH_PAYMENT_VOLUME_INR.labels(
            service=service,
            status=status_bucket,
            corridor=corridor,
            merchant_tier=merchant_tier,
        ).inc(amount_inr)

    if amount_inr >= 5000.0:
        FINTECH_HIGH_VALUE_PAYMENTS.labels(
            service=service,
            status=status_bucket,
            corridor=corridor,
        ).inc()


def emit_noisy_request_logs(
    logger: logging.Logger,
    *,
    tx_id: str,
    user_id: str,
    customer_email: str,
    card_last4: str,
    payload: dict[str, Any],
) -> None:
    """Trap 2: Log verbose debug traces and sensitive fields unnecessarily on healthy paths."""
    logger.debug(
        "request_headers_parsed tx_id=%s user_id=%s email=%s card_last4=%s step=validate_schema",
        tx_id,
        user_id,
        customer_email,
        card_last4,
    )
    logger.debug(
        "payload_serialization_complete tx_id=%s raw_keys=%s status=continue",
        tx_id,
        sorted(payload.keys()),
    )
