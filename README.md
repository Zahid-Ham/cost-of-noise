# KuberPay Observability — Cost of Noise (Observability Hackathon 2026, Track 2)

**Team**: **Code Creators**  
**Challenge**: *Track 2: The Cost of Noise — Smarter Signals, Lower Bills*

An over-instrumented **Fintech Payment & Ledger** microservices platform (`payment-gateway`, `ledger-service`, `fraud-check`) wired through **Grafana Alloy** to **Prometheus**, **Loki**, **Tempo**, **Grafana**, and the official **Grafana MCP server (`mcp/grafana`)** — delivering measured ingestion savings with zero blind spots on production faults.

---

## Problem & Proposed Solution

### The Problem
In the unmodified starter stack, observability costs explode while real incidents are buried:
- **Unbounded metric cardinality**: `fintech_http_requests_total` and `fintech_payment_volume_inr_total` export `user_id`, `tx_id`, `request_id`, and `instance_ip`, causing unbounded Prometheus series growth (`+1,254` new series per 120s) and breaking `rate()`/`increase()` on 1-sample series.
- **Verbose log flood & PII leaks**: Services emit constant `DEBUG` `heartbeat_ok` and `/health` probe logs plus raw `email=` and `card_last4=` fields into Loki.
- **100% unfiltered trace ingestion**: Every `/health` probe and routine low-value payment ships full span trees to Tempo.
- **Noisy, non-actionable alerts**: Legacy rules fire continuously on healthy traffic (`3/4` firing at baseline), masking `gateway_503`, `slow_settlement`, `fraud_timeout`, and HTTP `200` `silent_mismatch` incidents.

### Our Solution
1. **Metric Cardinality Optimisation** ([services/common/telemetry.py](services/common/telemetry.py), [telemetry/alloy/config.alloy](telemetry/alloy/config.alloy)): Removed unbounded labels at the source while preserving `service`, `endpoint`, `status`/`status_code`, `corridor`, `merchant_tier`, plus a bounded `fintech_high_value_payments_total` counter (`>= ₹5,000`) and a defensive `prometheus.relabel` `labeldrop` safeguard in Alloy.
2. **Log Noise Filtering & PII Masking** (`loki.process.filter_and_redact` in [telemetry/alloy/config.alloy](telemetry/alloy/config.alloy)): Scoped `stage.drop` to `level="DEBUG"` for `heartbeat_ok` and `health_probe status=ok`, and added `stage.replace` masking (`email=[REDACTED_EMAIL]`, `card_last4=****`) while keeping `WARN`, `ERROR`, `SILENT_SETTLEMENT_MISMATCH`, and `trace_id` 100% intact.
3. **Metric-First Pipeline & Tail-Based Trace Sampling** ([telemetry/alloy/config.alloy](telemetry/alloy/config.alloy)): Branched OTLP traces *before* sampling into `otelcol.connector.spanmetrics` (with exemplars), tagged `fintech.amount_inr >= 5000.0` via `otelcol.processor.transform`, and configured `otelcol.processor.tail_sampling` (`decision_wait=10s`) to drop routine `/health`, sample routine `/pay` at `10%`, and retain **100%** of errors, `>800ms`, high-value, and `silent_mismatch` traces.
4. **Incident-Safe Alerting & Dashboards**: Deleted all 4 legacy noisy rules via `deleteRules`, provisioned 6 symptom-based rules in `KuberPay — Financial & Operational Reliability`, and built 5 light-mode dashboards in `KuberPay Intelligence` (`scripts/generate_dashboards.py`).
5. **Official Grafana MCP Integration**: Connected `mcp/grafana` (`65` tools) using a dedicated read-only `Viewer` service account for live AI-assisted incident diagnosis.

---

## System Architecture

```mermaid
flowchart LR
  UI["KuberPay Checkout (:8080)"] --> PG["payment-gateway (:8011)"]
  TG["traffic-gen"] --> PG
  PG --> FC["fraud-check (:8013)"]
  PG --> LS["ledger-service (:8012)"]

  PG & FC & LS -->|"/metrics (bounded)"| ALLOY["Grafana Alloy (:4317 / :4318 / :12345)"]
  PG & FC & LS -->|"OTLP Traces & Logs"| ALLOY

  ALLOY -->|"relabel safeguard"| PROM["Prometheus (:9090)"]
  ALLOY -->|"spanmetrics + exemplars (pre-sampling)"| PROM
  ALLOY -->|"loki.process (drop noise + redact PII)"| LOKI["Loki (:3100)"]
  ALLOY -->|"tail_sampling (10% routine, 100% critical)"| TEMPO["Tempo (:3200)"]

  PROM & LOKI & TEMPO --> GRAF["Grafana (:3000) — 5 Dashboards & 6 Alerts"]
  GRAF <-->|"stdio (Viewer token)"| MCP["Official mcp/grafana (65 tools)"]
```

---

## Technology Stack
- **Services**: Python 3.12, FastAPI, OpenTelemetry SDK, `prometheus_client`, React + Vite + Nginx (`frontend`).
- **Observability Pipeline**: Grafana Alloy `v1.5.1`, Prometheus `v3.0.1`, Loki `3.3.2`, Tempo `2.6.1`, Grafana `11.4.0`.
- **AI Diagnostics**: Official `mcp/grafana` (`sha256:9362bcf6...`) over `stdio`.

---

## Final Combined Benchmark Results (`seed=2026`, `duration=120s`, `interval=0.75s`)

*(Note: The final combined pipeline includes `otelcol.connector.spanmetrics` with exemplars and `fintech_high_value_payments_total`. In Phase 03 before adding spanmetrics, isolated metric-only sample ingestion fell by **-82.10%** (`606.545 → 108.584 samples/s`).)*

| Signal / Metric | Baseline | Final Optimised | Measured Reduction |
|---|---:|---:|---:|
| `fintech_http_requests_total` active series | `2,076` | `6` | **-99.71%** |
| `fintech_payment_volume_inr_total` active series | `692` | `24` | **-96.53%** |
| TSDB head series growth (`120s` window) | `+1,254` | `+0` | **-100.00%** |
| Whole-pipeline sample ingestion rate | `606.545 samples/s` | `292.987 samples/s` | **-51.70%** |
| Samples per `/pay` request | `574.221` | `298.321` | **-48.05%** |
| Loki log-content bytes (`bytes_over_time`) | `1,135,099 B` | `751,989 B` | **-33.75%** |
| Alloy compressed wire bytes | `179,014 B` | `111,409 B` | **-37.77%** |
| `DEBUG` heartbeats / `/health` probe logs | `192` / `420` | `0` / `0` | **-100.00%** |
| Raw `email` / `card_last4` leaks (post-cutover) | `140` / `140` | `0` / `0` (`140` redacted) | **100% redacted** |
| Tempo exported spans (`120s` + settle) | `3,757` | `527` | **-85.97%** |
| Tempo exported span rate | `28.346 spans/s` | `3.697 spans/s` | **-86.96%** |
| Legacy noisy alerts firing on normal traffic | `3 / 4` | `0 / 6` | **0 false positives** |

### Critical Retention & Financial Reconciliation
- **Financial Reconciliation**: Phase 03 isolated benchmark reconciled `140/140` `/pay` requests and `INR 263,723.26 / 263,723.26` (**exact**).
- **Critical Trace Retention (Final)**: High-value `>= ₹5,000` (`14/14` = **100%**), `slow_settlement` (`5/5` = **100%**), `fraud_timeout` (`4/4` = **100%**), `silent_mismatch` (`20/20` = **100%**), `gateway_503` (`9/11` in Tempo search window). Routine `/health` traces: `0/420` (**100% dropped**).
- **MCP End-to-End Trace Correlation**: Verified `tx_799f7aa931b1` (`HTTP 200`, `charged=6500.0`, `settled=650.0`) via MCP `query_loki_logs` → `trace_id: 165605802a3d1349d4db1f4f479de8ec` → full 17-span Tempo trace across `fraud-check`, `ledger-service`, `payment-gateway`.

---

## Grafana Dashboards (`http://localhost:3000`, `admin`/`admin`)
- **01 Executive Optimisation Overview** (Home): `http://localhost:3000/d/kuberpay-overview`
- **02 Metric Cardinality Intelligence**: `http://localhost:3000/d/kuberpay-metrics`
- **03 Log Noise & Privacy Intelligence**: `http://localhost:3000/d/kuberpay-logs`
- **04 Trace Sampling Intelligence**: `http://localhost:3000/d/kuberpay-traces`
- **05 Financial Integrity & Incident Command Center**: `http://localhost:3000/d/kuberpay-incidents`

---

## Quick Start, Fault Replay & MCP Setup

```powershell
Copy-Item .env.example .env
docker compose up --build -d
```

- **Checkout UI**: `http://localhost:8080`
- **Replay Production Faults**:
  ```powershell
  docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15
  ```
- **Run Unit Tests**:
  ```powershell
  docker compose exec payment-gateway pytest -q
  ```
- **Official Grafana MCP Setup**: See [docs/grafana-mcp-setup.md](docs/grafana-mcp-setup.md).
- **Judging Demo Script**: See [docs/JUDGING_DEMO.md](docs/JUDGING_DEMO.md) and [docs/FINAL_RESULTS.md](docs/FINAL_RESULTS.md).

## Known Limitations
- **Historical Volumes**: Existing Prometheus/Loki volumes retain pre-optimisation data within the 6h retention window; use `last_over_time(...[30s])` and `now-15m` windows for live post-cutover views.
- **No Direct Tempo Tool in `mcp/grafana`**: `mcp/grafana` (`65` tools) does not expose a direct Tempo query tool; trace correlation extracts `trace_id` via MCP `query_loki_logs` and inspects the trace via Tempo API / Grafana Explore.
- **Exemplars on Sampled-Out Traces**: Exemplars generated pre-sampling on routine low-value traces may return `404` in Tempo, while retained critical/fault traces resolve `200`.

---

**Team Credits**: Built by **Code Creators** for Observability Hackathon 2026 (Track 2). Do not open PRs back to `grafanamumbai/cost-of-noise`.
