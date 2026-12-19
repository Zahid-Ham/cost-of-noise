# Telemetry Evidence Summary (optimised)

- **Captured at**: 2026-12-19T08:18:31.623339+00:00
- **Workload**: seed=2026, duration=120s, interval=0.75s, pay_requests=140, health_requests=420

## Prometheus
- `prometheus_tsdb_head_series`: begin=11769.0, end=11769.0
- `fintech_http_requests_total` series: begin=6.0, end=6.0
- `fintech_payment_volume_inr_total` series: begin=21.0, end=21.0
- Actual sample ingestion rate: 115.738 samples/s
- Label cardinality: user_id=1.0, tx_id=1.0, request_id=1.0, instance_ip=1.0

## Loki
- Log-content bytes (`bytes_over_time`): 751989.0
- Alloy wire bytes (`loki_write_sent_bytes_total` delta): 111417.0
- Total log records: 1120.0
- DEBUG heartbeats: 0.0, health_probe: 0.0
- PII raw (email / card_last4): 0.0 / 0.0
- PII redacted (email / card_last4): 140.0 / 140.0
- Trace ID correlation available: True

## Tempo & Alloy
- Received spans/sec: 28.944
- Exported spans/sec: 28.944

## Grafana Alerts
- `Legacy Latency Warning (Too Sensitive - 20ms)`: **firing**
- `Duplicate Latency Check (Redundant Rule)`: **firing**
- `Traffic Active Noise Ping`: **firing**
- `TSDB Active Series Over 200`: **firing**

## Fault Replay Verification
- `gateway_503`: pay_2xx=5, pay_5xx=15, slow(>800ms)=0, silent_mismatches=0
- `slow_settlement`: pay_2xx=5, pay_5xx=0, slow(>800ms)=5, silent_mismatches=0
- `fraud_timeout`: pay_2xx=4, pay_5xx=4, slow(>800ms)=4, silent_mismatches=0
- `silent_mismatch`: pay_2xx=20, pay_5xx=0, slow(>800ms)=0, silent_mismatches=20

## Before vs. After Comparison (Measured)

| Metric | Baseline | Phase 04 | Reduction |
|---|---:|---:|---:|
| Log-content bytes (`bytes_over_time`) | 1,135,099 B | 751,989 B | **33.75%** |
| Bytes per payment request | 8,107.85 B | 5,371.35 B | **33.75%** |
| Compressed Alloy wire bytes | 179,014 B | 111,417 B | **37.76%** |
| Total log records | 1,732 | 1,120 | **35.33%** |
| `DEBUG` heartbeats (`heartbeat_ok`) | 192 | 0 | **100%** |
| Health probes (`health_probe status=ok`) | 420 | 0 | **100%** |
| Raw `email` occurrences | 140 | 0 (140 redacted) | **100% redacted** |
| Raw `card_last4` occurrences | 140 | 0 (140 redacted) | **100% redacted** |

## Protected Log Retention (Fault Replay)
- `gateway_503`: 15/15 `payment_gateway_rejected` (`ERROR`) retained.
- `fraud_timeout`: 4/4 `fraud_model_timeout` (`ERROR`) retained.
- `silent_mismatch`: 20/20 `SILENT_SETTLEMENT_MISMATCH` (`ERROR`) + 20/20 `ledger_amount_divergence` (`WARN`) retained (HTTP `200`).
- `slow_settlement`: 1/1 `fault_mode_changed` (`WARN`) + all `INFO` completion logs retained.
- Zero raw PII (`raw_email=0`, `raw_card_last4=0`) across all fault modes.
