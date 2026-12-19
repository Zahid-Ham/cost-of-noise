# Track 2 Hackathon Plan — The Cost of Noise: Smarter Signals, Lower Bills

## 1. Repository Analysis

### Architecture & Services
- **`frontend`** (`services/frontend`, `:8080`): Vite/React/Nginx UI ("Fintech Merchant Checkout & Settlement Simulator") proxying `/api/pay` to `payment-gateway:8011/pay` and `/health/{gateway,ledger,fraud}` to the backend services.
- **`payment-gateway`** (`services/payment_gateway/app.py`, `:8011`): Authorizes INR payments (`POST /pay`), calls `fraud-check` and `ledger-service`, exposes `/metrics`, `/health`, and `POST /admin/fault` (`VALID_MODES`: `normal`, `gateway_503`, `slow_settlement`, `silent_mismatch`, `fraud_timeout`).
- **`ledger-service`** (`services/ledger_service/app.py`, `:8012`): Commits double-entry settlement records (`POST /ledger/record`), checks `abs(charged_inr - settled_inr) > 0.01`, logs `ledger_amount_divergence` (`WARN`) on mismatch.
- **`fraud-check`** (`services/fraud_check/app.py`, `:8013`): Scores transactions (`POST /fraud/score`), emits verbose `DEBUG` logs, and simulates 1.5s + HTTP `504` (`fraud_model_timeout`) when `simulate_timeout=True` (70% probability).
- **`traffic-gen`** (`services/traffic_gen/runner.py`): Sends continuous `/health` probes to all 3 backend services + `/pay` requests every `0.75s` (`usr_00001`–`usr_05000`, 8% high-value `5500–24000 INR`, PII fields `customer_email` and `card_last4`). Also supports `--replay-faults --duration 15`.
- **`telemetry/`**:
  - `alloy/config.alloy`: Grafana Alloy v1.5.1 (`:4317`, `:4318`, `:12345`). Currently scrapes `/metrics` every `10s` with `prometheus.relabel.passthrough` (no label dropping), and forwards 100% of OTLP traces to Tempo and 100% of OTLP logs through `loki.process.passthrough` to Loki.
  - `prometheus/prometheus.yml`: Scrapes `localhost:9090` and `alloy:12345`, remote-write receiver + exemplar storage enabled.
  - `loki/loki.yaml`: TSDB v13, 6h retention, `allow_structured_metadata: true`.
  - `tempo/tempo.yaml`: Local trace storage, 6h retention.
  - `grafana/provisioning/datasources/datasources.yaml`: Prometheus (`uid: prometheus`, exemplar->Tempo), Loki (`uid: loki`, derived `TraceID`->Tempo), Tempo (`uid: tempo`, tracesToLogsV2/tracesToMetrics/serviceMap).
  - `grafana/provisioning/alerting/noisy-alerts.yaml`: Folder `Fintech-Noise`, group `noisy_legacy_alerts` (`10s` interval) with 4 noisy/duplicate/unactionable rules.

### Exact Fault & Signal Representations
- **HTTP 5xx failures**: `fintech_http_requests_total{status_code=~"5.."}`, `fintech_request_duration_seconds_{bucket,count,sum}{status="error"}`, span attribute `error=true` (on `gateway_503` and `httpx.HTTPError` `504`), `ERROR` logs (`payment_gateway_rejected`, `downstream_http_error`, `fraud_model_timeout`).
- **Slow transactions**: `fintech_request_duration_seconds_bucket` (`> 0.8s` / `1.0–2.2s` delay in `slow_settlement`), span attribute `fintech.settlement_delay_s` on `payment.authorize`.
- **High-value INR payments**: `fintech_payment_volume_inr_total` (counter incremented by `amount_inr`), span attribute `fintech.amount_inr` on `payment.authorize` and `fraud.evaluate` (high-value traffic is `5500–24000 INR`).
- **Fraud timeouts**: `fraud-check` sleeps `1.5s` and returns HTTP `504` (`fraud_model_timeout` `ERROR` log); `payment-gateway` returns HTTP `502` (`fraud check unavailable`); `fintech_http_requests_total{service="fraud-check",status_code="504"}` and `{service="payment-gateway",status_code="502"}`.
- **Silent settlement mismatches (HTTP 200)**: `fintech_silent_settlement_mismatch_total{service="payment-gateway",corridor=...}`, span attributes `fintech.silent_mismatch=true`, `fintech.charged_inr`, `fintech.settled_inr`, `fintech.ledger_mismatch=true` (on `ledger.commit`), `ERROR` log `SILENT_SETTLEMENT_MISMATCH ... status=200` (`payment-gateway`), and `WARN` log `ledger_amount_divergence` (`ledger-service`).

---

## 2. Mandatory Requirements & Ground Rules

1. **Cardinality & Metric Bill Optimization (Alloy + Prometheus)**: Drop unbounded labels (`user_id`, `tx_id`, `request_id`, `instance_ip`) via `prometheus.relabel` (and/or source cleanup) while preserving `service`, `endpoint`, `status`/`status_code`, `corridor`, `merchant_tier`. Measure Before vs. After `prometheus_tsdb_head_series` and sample rates.
2. **Log Noise Filtering & PII Masking (Alloy + Loki)**: Configure `loki.process` (`stage.drop`, `stage.replace`) to drop `DEBUG` heartbeats and `/health` probe logs, and redact `customer_email` / `card_last4`. Preserve `WARN`/`ERROR` and `SILENT_SETTLEMENT_MISMATCH` with `trace_id`. Measure Before vs. After `bytes_rate`.
3. **Metric-First Pipeline & Tail-Based Trace Sampling (Alloy + Tempo)**: Derive RED metrics before sampling via `otelcol.connector.spanmetrics` (with exemplars), drop `/health` spans, and configure `otelcol.processor.tail_sampling` to sample routine `200` traces down (e.g., 5%–10%) while keeping 100% of `5xx`, slow (`>800ms`), high-value INR, and `silent_mismatch` traces. Measure Before vs. After spans/sec.
4. **Alert Noise Cleanup & Incident-Safe Alerting (Grafana Unified Alerting)**: Clean up `noisy-alerts.yaml` (remove/silence duplicate and flapping rules) and configure symptom-based actionable alerts (high-value `5xx` burn, p95 latency degradation, `fintech_silent_settlement_mismatch_total` detection).
5. **Grafana MCP (`mcp-grafana`) + Live Fault Replay Verification**: Configure `mcp-grafana` against `http://localhost:3000` (`admin`/`admin`), run `--replay-faults` / `POST /admin/fault`, and verify live metrics, logs, traces, and firing alerts with zero blind spots.

**Anti-Shortcut & Ground Rules**:
- No blind dropping of errors or disabling pipelines; must prove Before vs. After savings AND pass live fault replay.
- Work exclusively inside this fork; do not open PRs to `grafanamumbai/cost-of-noise`.

---

## 3. Baseline Startup & Observed Baseline Measurements

### Startup Instructions
```powershell
Copy-Item .env.example .env
docker compose up --build -d
```
*(Ensure ports `3000`, `3100`, `3200`, `4317`, `4318`, `8011–8013`, `8080`, `9090`, `12345` are free before starting.)*

### Captured Baseline Evidence (Unmodified Stack)
- **Prometheus**: `prometheus_tsdb_head_series = 1763` (growing continuously with every `tx_id`/`request_id`/`user_id`); `count(fintech_http_requests_total) = 164`, `count(fintech_payment_volume_inr_total) = 51` right after startup.
- **Loki**: Labels `['exporter', 'job', 'level', 'service_name']`; `sum(bytes_rate({service_name=~".+"}[1m])) ≈ 7297.8 B/s`; `sum(rate({service_name=~".+"}[1m])) ≈ 11.13 lines/s` (flooded with `DEBUG` heartbeats, `/health` probes, `email=...`, `card_last4=...`).
- **Tempo**: 100% of traces ingested including `GET /health` and routine `POST /pay` spans (`fintech.amount_inr`, `fintech.corridor`, `fintech.fault_mode`, `fintech.ledger_mismatch`, `fintech.risk_score`, `fintech.tx_id`).
- **Grafana Alerts (`Fintech-Noise`)**: 3 of 4 rules firing immediately on healthy baseline traffic (`Legacy Latency Warning (Too Sensitive - 20ms)`, `Duplicate Latency Check (Redundant Rule)`, `TSDB Active Series Over 200`).

---

## 4. Implementation Roadmap (3–4 Hour Target)

1. **Phase 1 — Metrics Cardinality Reduction (~30m)**: Update `telemetry/alloy/config.alloy` (`prometheus.relabel`) to drop `user_id`, `tx_id`, `request_id`, `instance_ip` (and aggregate/drop high-cardinality series safely), reload Alloy (`POST http://localhost:12345/-/reload`), and record After `prometheus_tsdb_head_series`.
2. **Phase 2 — Log Filtering & PII Redaction (~30m)**: Configure `loki.process` in `telemetry/alloy/config.alloy` to drop `DEBUG` / `/health` logs and mask emails + `card_last4`, verify `WARN`/`ERROR`/`SILENT_SETTLEMENT_MISMATCH` + `trace_id` remain searchable, and record After `bytes_rate`.
3. **Phase 3 — Spanmetrics & Tail-Based Trace Sampling (~45m)**: Add `otelcol.filter` (drop `/health` spans), `otelcol.connector.spanmetrics`, and `otelcol.processor.tail_sampling` in `telemetry/alloy/config.alloy`, and verify spans/sec savings + 100% retention of error/slow/high-value/mismatch traces.
4. **Phase 4 — Alerting Cleanup (~30m)**: Replace `noisy-alerts.yaml` rules with symptom-based alerts (`5xx` error rate, p95 latency > threshold, silent settlement mismatch counter > 0).
5. **Phase 5 — `mcp-grafana` & Live Fault Replay Verification (~45m)**: Configure `mcp-grafana`, run `docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15`, and verify all 4 fault modes trigger expected alerts and remain diagnosable.

---

## 5. Identified Risks & Mitigations
- **Port Conflicts on Localhost**: Unrelated `demo-*` containers previously occupied `:3000`, `:3100`, `:3200`, `:4317–4318`, `:9090`. Mitigated by stopping conflicting containers (preserving volumes).
- **Loki/Tempo Startup Warmup**: `/ready` returned `503` for the first ~10–15s before transitioning to `200`. Wait ~15–20s after `docker compose up -d` before running baseline queries.
- **Alloy Config Syntax / Reload**: Always test Alloy reloads via `POST http://localhost:12345/-/reload` and check `docker logs alloy` for component errors.
- **Blind Spot Risk**: Over-aggressive `tail_sampling` or `loki.process` drops could hide `SILENT_SETTLEMENT_MISMATCH` (HTTP `200`) or `fraud_timeout`. Always validate with `--replay-faults`.
