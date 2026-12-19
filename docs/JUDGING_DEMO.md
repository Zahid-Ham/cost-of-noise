# Judging Demonstration Script (5–7 Minutes)

**Team**: Code Creators — Track 2: *The Cost of Noise — Smarter Signals, Lower Bills*

## 0. Pre-Demo Checklist (30s)
- Verify all 10 containers are running (`docker compose ps`) and `payment-gateway` is in `mode=normal`:
  ```powershell
  curl.exe -s http://localhost:8011/health
  ```
- Open **KuberPay Checkout UI**: `http://localhost:8080`
- Open **Grafana (`KuberPay Intelligence`)**: `http://localhost:3000` (loads **01 Executive Optimisation Overview** as Home in light theme).

## 1. Executive Scorecard & Cost-Cut Proof (90s)
- On **01 Executive Optimisation Overview** (`http://localhost:3000/d/kuberpay-overview`):
  - Highlight the **Final Combined Benchmark** scorecard (`seed=2026`, `120s`, `0.75s` interval) vs. unmodified baseline.
  - Show live `HTTP Series`, `Sample Rate` (`samples/s`), `Alloy Health` (`Healthy`), and `Span Cut %`.
- Click top nav **02 Metrics** (`http://localhost:3000/d/kuberpay-metrics`):
  - Show `fintech_http_requests_total` reduced from `2076` → `3–6` active series, unbounded labels (`user_id`, `tx_id`, `request_id`, `instance_ip`) removed, while `corridor` and `merchant_tier` INR volume remain **100% reconciled**.

## 2. Log Noise Filtering & PII Masking (60s)
- Click top nav **03 Logs & PII** (`http://localhost:3000/d/kuberpay-logs`):
  - Show `Dropped Heartbeats` and `Dropped Health Logs` actively incrementing in Alloy `loki.process`.
  - Point out `Raw Email Leaks = 0` and `Raw Card Leaks = 0` on post-cutover logs, with `Redacted PII` showing `[REDACTED_EMAIL]` and `card_last4=****` in the live log stream while preserving `trace_id`.

## 3. Metric-First Spanmetrics & Tail-Based Sampling (60s)
- Click top nav **04 Traces & RED** (`http://localhost:3000/d/kuberpay-traces`):
  - Show `Rx Spans/s` vs `Tx Spans/s` (~88–90% span drop) while unsampled server-side RED quantiles (`p50`, `p95`, `p99`) remain exact via `otelcol.connector.spanmetrics`.
  - Explain `otelcol.processor.tail_sampling` (`decision_wait=10s`): `0%` routine `/health`, `~10%` routine `/pay`, `100%` retention for errors, `>800ms`, `>= ₹5,000` (`fintech.high_value`), and `silent_mismatch`.

## 4. Live Fault Replay & MCP Incident Diagnosis (2m)
- Trigger `silent_mismatch` (HTTP `200` returning 10× under-settlement):
  ```powershell
  curl.exe -s -X POST http://localhost:8011/admin/fault -H "Content-Type: application/json" -d "{\"mode\":\"silent_mismatch\"}"
  ```
- Submit a payment in **KuberPay Checkout** (`http://localhost:8080`) or via `POST /pay`, then open **05 Incidents** (`http://localhost:3000/d/kuberpay-incidents`) to show `Mismatch (5m)` turning red and `Silent Settlement Mismatch — Critical` firing.
- Ask Antigravity (connected to official `mcp-grafana`):
  > *"Using the Grafana MCP tools, check if any critical alerts are firing, query `fintech_silent_settlement_mismatch_total`, and pull the `SILENT_SETTLEMENT_MISMATCH` and `ledger_amount_divergence` logs from Loki with their `trace_id`."*
- Inspect the extracted `trace_id` in Grafana Explore / Tempo (`{span.fintech.silent_mismatch=true}`) showing all 17 spans across `payment-gateway`, `fraud-check`, and `ledger-service`.
- Restore normal mode and confirm alert recovery:
  ```powershell
  curl.exe -s -X POST http://localhost:8011/admin/fault -H "Content-Type: application/json" -d "{\"mode\":\"normal\"}"
  ```
