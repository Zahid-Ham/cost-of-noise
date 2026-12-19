# Phase 06 Alerting Validation Summary

- **Baseline rules**: 4 (3 firing on healthy traffic)
- **Optimised rules**: 6 (0 firing on healthy traffic)

## Fault Detection Latencies & Recovery
- `gateway_503_and_high_value`: all_fired=True, latencies={'Payment Gateway Availability — Critical': 27.43, 'High-Value Payment Failure — Critical': 29.74}
- `slow_settlement`: all_fired=True, latencies={'Settlement Latency Degradation — Warning': 43.98}
- `fraud_timeout`: all_fired=True, latencies={'Fraud Service Degradation — Warning': 34.48}
- `silent_mismatch`: all_fired=True, latencies={'Silent Settlement Mismatch — Critical': 24.37}
- `telemetry_pipeline_failure`: all_fired=True, latencies={'Telemetry Pipeline Failure — Critical': 32.46}
- **All 6 recovered to Normal**: True (`{'Silent Settlement Mismatch — Critical': 30.26, 'High-Value Payment Failure — Critical': 35.29, 'Payment Gateway Availability — Critical': 5.05, 'Settlement Latency Degradation — Warning': 20.2, 'Fraud Service Degradation — Warning': 5.05, 'Telemetry Pipeline Failure — Critical': 20.2}`)
