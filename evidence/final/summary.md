# Telemetry Evidence Summary (optimised)

- **Captured at**: 2026-12-19T09:43:51.270400+00:00
- **Workload**: seed=2026, duration=120s, interval=0.75s, pay_requests=140, health_requests=420

## Prometheus
- `prometheus_tsdb_head_series`: begin=12921.0, end=12921.0
- `fintech_http_requests_total` series: begin=6.0, end=6.0
- `fintech_payment_volume_inr_total` series: begin=24.0, end=24.0
- Actual sample ingestion rate: 292.987 samples/s
- Label cardinality: user_id=1.0, tx_id=1.0, request_id=1.0, instance_ip=1.0

## Loki
- Log-content bytes (`bytes_over_time`): 751989.0
- Alloy wire bytes (`loki_write_sent_bytes_total` delta): 111409.0
- Total log records: 1120.0
- DEBUG heartbeats: 0.0, health_probe: 0.0
- PII raw (email / card_last4): 0.0 / 0.0
- PII redacted (email / card_last4): 140.0 / 140.0
- Trace ID correlation available: True

## Tempo & Alloy
- Received spans/sec: 26.924
- Exported spans/sec: 3.697

## Grafana Alerts
- `Silent Settlement Mismatch — Critical`: **inactive**
- `High-Value Payment Failure — Critical`: **inactive**
- `Payment Gateway Availability — Critical`: **inactive**
- `Settlement Latency Degradation — Warning`: **inactive**
- `Fraud Service Degradation — Warning`: **inactive**
- `Telemetry Pipeline Failure — Critical`: **inactive**

## Fault Replay Verification
- `gateway_503`: pay_2xx=9, pay_5xx=11, slow(>800ms)=0, silent_mismatches=0
- `slow_settlement`: pay_2xx=5, pay_5xx=0, slow(>800ms)=5, silent_mismatches=0
- `fraud_timeout`: pay_2xx=4, pay_5xx=4, slow(>800ms)=4, silent_mismatches=0
- `silent_mismatch`: pay_2xx=20, pay_5xx=0, slow(>800ms)=0, silent_mismatches=20
