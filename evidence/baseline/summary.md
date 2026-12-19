# Telemetry Evidence Summary (baseline)

- **Captured at**: 2026-12-19T07:19:46.973727+00:00
- **Workload**: seed=2026, duration=120s, interval=0.75s, pay_requests=140, health_requests=420

## Prometheus
- `prometheus_tsdb_head_series`: begin=5730.0, end=6984.0
- `fintech_http_requests_total` series: begin=1633.0, end=2076.0
- `fintech_payment_volume_inr_total` series: begin=549.0, end=692.0
- Actual sample ingestion rate: 606.545 samples/s
- Label cardinality: user_id=514.0, tx_id=692.0, request_id=2076.0, instance_ip=3.0

## Loki
- Log-content bytes (`bytes_over_time`): 1135099.0
- Alloy wire bytes (`loki_write_sent_bytes_total` delta): 179014.0
- Total log records: 1732.0
- DEBUG heartbeats: 192.0, health_probe: 420.0
- PII occurrences (email / card_last4): 140.0 / 140.0
- Trace ID correlation available: True

## Tempo & Alloy
- Received spans/sec: 28.346
- Exported spans/sec: 28.346

## Grafana Alerts
- `Legacy Latency Warning (Too Sensitive - 20ms)`: **firing**
- `Duplicate Latency Check (Redundant Rule)`: **firing**
- `Traffic Active Noise Ping`: **inactive**
- `TSDB Active Series Over 200`: **firing**

## Fault Replay Verification
- `gateway_503`: pay_2xx=6, pay_5xx=14, slow(>800ms)=0, silent_mismatches=0
- `slow_settlement`: pay_2xx=6, pay_5xx=0, slow(>800ms)=6, silent_mismatches=0
- `fraud_timeout`: pay_2xx=1, pay_5xx=5, slow(>800ms)=5, silent_mismatches=0
- `silent_mismatch`: pay_2xx=20, pay_5xx=0, slow(>800ms)=0, silent_mismatches=20
