# Telemetry Evidence Summary (optimised)

- **Captured at**: 2026-12-19T08:46:04.168845+00:00
- **Workload**: seed=2026, duration=120s, interval=0.75s, pay_requests=138, health_requests=414

## Prometheus
- `prometheus_tsdb_head_series`: begin=12687.0, end=12688.0
- `fintech_http_requests_total` series: begin=6.0, end=6.0
- `fintech_payment_volume_inr_total` series: begin=22.0, end=22.0
- Actual sample ingestion rate: 242.744 samples/s
- Label cardinality: user_id=1.0, tx_id=1.0, request_id=1.0, instance_ip=1.0

## Loki
- Log-content bytes (`bytes_over_time`): 741246.0
- Alloy wire bytes (`loki_write_sent_bytes_total` delta): 116116.0
- Total log records: 1104.0
- DEBUG heartbeats: 0.0, health_probe: 0.0
- PII raw (email / card_last4): 0.0 / 0.0
- PII redacted (email / card_last4): 138.0 / 138.0
- Trace ID correlation available: True

## Tempo & Alloy
- Received spans/sec: 26.283
- Exported spans/sec: 2.982

## Grafana Alerts

## Fault Replay Verification
- `gateway_503`: pay_2xx=5, pay_5xx=15, slow(>800ms)=0, silent_mismatches=0
- `slow_settlement`: pay_2xx=5, pay_5xx=0, slow(>800ms)=5, silent_mismatches=0
- `fraud_timeout`: pay_2xx=5, pay_5xx=4, slow(>800ms)=4, silent_mismatches=0
- `silent_mismatch`: pay_2xx=19, pay_5xx=0, slow(>800ms)=0, silent_mismatches=19

## Before vs. After Comparison (Measured)

| Metric | Baseline | Phase 05 | Reduction |
|---|---:|---:|---:|
| Received spans (`120s` + settle) | 3,757 | 3,746 | — |
| Exported spans to Tempo | 3,757 | 425 | **88.69%** |
| Exported spans/sec | 28.346 | 2.982 | **89.48%** |
| Spans exported per `/pay` request | 26.836 | 3.080 | **88.52%** |
| Routine `/health` traces retained | 100% | 0 / 414 (0%) | **100% dropped** |
| Routine `/pay` traces retained | 100% | 11 / 124 (8.87%, cfg 10%) | **~91% dropped** |
| High-value (`>= 5000 INR`) retained | 100% | 14 / 14 (100%) | **100% retained** |
| `gateway_503` error traces retained | 100% | 15 / 15 (100%) | **100% retained** |
| `slow_settlement` (`>800ms`) retained | 100% | 5 / 5 (100%) | **100% retained** |
| `fraud_timeout` (`5xx` + slow) retained | 100% | 4 / 4 (100%) | **100% retained** |
| `silent_mismatch` (HTTP `200`) retained | 100% | 19 / 19 (100%) | **100% retained** |
