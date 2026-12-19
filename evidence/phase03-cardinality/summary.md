# Telemetry Evidence Summary (optimised)

- **Captured at**: 2026-12-19T07:30:43.635355+00:00
- **Workload**: seed=2026, duration=120s, interval=0.75s, pay_requests=140, health_requests=420

## Prometheus
- `prometheus_tsdb_head_series`: begin=11696.0, end=11725.0
- `fintech_http_requests_total` series: begin=3796.0, end=3796.0
- `fintech_payment_volume_inr_total` series: begin=1279.0, end=1279.0
- Actual sample ingestion rate: 108.584 samples/s
- Label cardinality: user_id=1.0, tx_id=1.0, request_id=1.0, instance_ip=1.0

## Loki
- Log-content bytes (`bytes_over_time`): 1125700.0
- Alloy wire bytes (`loki_write_sent_bytes_total` delta): 178876.0
- Total log records: 1718.0
- DEBUG heartbeats: 189.0, health_probe: 417.0
- PII occurrences (email / card_last4): 139.0 / 139.0
- Trace ID correlation available: True

## Tempo & Alloy
- Received spans/sec: 28.375
- Exported spans/sec: 28.375

## Grafana Alerts
- `Legacy Latency Warning (Too Sensitive - 20ms)`: **firing**
- `Duplicate Latency Check (Redundant Rule)`: **firing**
- `Traffic Active Noise Ping`: **firing**
- `TSDB Active Series Over 200`: **firing**

## Fault Replay Verification
- `gateway_503`: pay_2xx=9, pay_5xx=11, slow(>800ms)=0, silent_mismatches=0
- `slow_settlement`: pay_2xx=5, pay_5xx=0, slow(>800ms)=5, silent_mismatches=0
- `fraud_timeout`: pay_2xx=2, pay_5xx=5, slow(>800ms)=5, silent_mismatches=0
- `silent_mismatch`: pay_2xx=20, pay_5xx=0, slow(>800ms)=0, silent_mismatches=20

## Before vs. After Comparison (Measured)

| Metric | Baseline | Phase 03 | Reduction |
|---|---:|---:|---:|
| `fintech_http_requests_total` active series | 2076 | 3 | **99.86%** |
| `fintech_payment_volume_inr_total` active series | 692 | 12 | **98.27%** |
| Removed labels (`user_id`, `tx_id`, `request_id`, `instance_ip`) | 514 / 692 / 2076 / 3 | 0 / 0 / 0 / 0 | **100%** |
| TSDB head series growth (`120s` window) | +1254 (5730→6984) | +29 (11696→11725) | **97.69%** |
| Sample ingestion rate | 606.545 samples/s | 108.584 samples/s | **82.10%** |
| Samples per `/pay` request | 574.221 | 102.693 | **82.12%** |
| Request-count reconciliation (`/pay`) | Unreliable (`rate()`=0.0) | 140 / 140 (exact) | **Exact** |
| INR volume reconciliation (`2xx`) | Unreliable (`increase()`=0.0) | INR 263723.26 / 263723.26 | **Exact** |
| p95 latency | 0.0927 s | 0.0922 s | Preserved |
