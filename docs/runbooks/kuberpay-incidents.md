# KuberPay Incident Investigation Runbooks

> **Demo vs. Production Settings**: For live hackathon fault-replay demonstrations (~10–20s fault bursts), the provisioned rules use `interval: 10s` and `for: 10s` (or `0s` for critical mismatch/pipeline loss). In production, use `interval: 30s–60s` and `for: 2m–5m` to absorb transient blips.

## 1. Silent Settlement Mismatch (`kuberpay_silent_mismatch_crit`)
- **Impact**: Customers are charged full `INR` amounts with HTTP `200`, while `ledger-service` records a divergent settled amount (financial integrity loss).
- **Prometheus**: `sum by (corridor) (increase(fintech_silent_settlement_mismatch_total[2m]))`
- **Loki**: `{service_name=~"payment-gateway|ledger-service"} |= "SILENT_SETTLEMENT_MISMATCH" or |= "ledger_amount_divergence"` — extract `trace_id` / `tx_id`.
- **Tempo**: `{span.fintech.silent_mismatch=true}` or `{span.fintech.ledger_mismatch=true}` (100% retained).

## 2. High-Value Payment Failure (`kuberpay_high_value_failure_crit`)
- **Impact**: Elevated `5xx` failures on high-value (`>= 5000 INR`) transactions.
- **Prometheus**: `sum by (corridor) (rate(fintech_high_value_payments_total{status="error"}[2m])) / sum by (corridor) (rate(fintech_high_value_payments_total[2m]))`
- **Loki**: `{service_name="payment-gateway", level="ERROR"}`
- **Tempo**: `{span.fintech.high_value=true && (status=error || span.http.status_code>=500)}` (100% retained).

## 3. Payment Gateway Availability (`kuberpay_gateway_availability_crit`)
- **Impact**: Acquiring bank or downstream `5xx` outage on `POST /pay`.
- **Prometheus**: `sum(rate(fintech_http_requests_total{service="payment-gateway",endpoint="/pay",status_code=~"5.."}[1m])) / sum(rate(fintech_http_requests_total{service="payment-gateway",endpoint="/pay"}[1m]))`
- **Loki**: `{service_name="payment-gateway", level="ERROR"} |= "payment_gateway_rejected" or |= "downstream_http_error"`
- **Tempo**: `{resource.service.name="payment-gateway" && (status=error || span.http.status_code>=500)}` (100% retained).

## 4. Settlement Latency Degradation (`kuberpay_settlement_latency_warn`)
- **Impact**: `POST /pay` p95 latency exceeds `800ms` (excludes `/health` probes).
- **Prometheus**: `histogram_quantile(0.95, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket{service_name="payment-gateway",http_route="/pay",span_kind="SPAN_KIND_SERVER"}[1m])))`
- **Loki**: `{service_name="payment-gateway"} |= "payment_completed"` (check `trace_id` during spike).
- **Tempo**: `{resource.service.name="payment-gateway" && duration>800ms}` (100% retained, inspect `fintech.settlement_delay_s`).

## 5. Fraud Service Degradation (`kuberpay_fraud_degradation_warn`)
- **Impact**: `fraud-check` returning HTTP `504` timeouts (`1.5s`+), causing `payment-gateway` `502` failures.
- **Prometheus**: `sum(rate(fintech_http_requests_total{service="fraud-check",endpoint="/fraud/score",status_code=~"5.."}[1m])) / sum(rate(fintech_http_requests_total{service="fraud-check",endpoint="/fraud/score"}[1m]))`
- **Loki**: `{service_name="fraud-check", level="ERROR"} |= "fraud_model_timeout"`
- **Tempo**: `{resource.service.name="fraud-check" && (span.http.status_code>=500 || duration>800ms)}` (100% retained).

## 6. Telemetry Pipeline Failure (`kuberpay_telemetry_pipeline_crit`)
- **Impact**: Grafana Alloy is down/unreachable or failing to export spans/samples; blind spots possible.
- **Prometheus**: `up{job="alloy"} == 0 or absent(up{job="alloy"})` and `rate(otelcol_exporter_send_failed_spans_total[1m]) > 0`
- **Action**: Check `docker ps`, `docker logs alloy --tail 50`, and `http://localhost:12345/-/ready`.
