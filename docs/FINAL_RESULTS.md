# Final Results & Evidence Summary

**Team**: Code Creators — Track 2: *The Cost of Noise — Smarter Signals, Lower Bills*

## 1. Measured Final Benchmark (`evidence/final/` vs `evidence/baseline/`)
Workload: `seed=2026`, `duration=120s`, `interval=0.75s` (`traffic-gen` paused during benchmark).

| Metric | Baseline | Final Optimised | Measured Change | Evidence |
|---|---:|---:|---:|---|
| `fintech_http_requests_total` active series | 2,076 | 6 | **-99.71%** | [comparison.json](../evidence/final/comparison.json) |
| `fintech_payment_volume_inr_total` active series | 692 | 24 | **-96.53%** | [comparison.json](../evidence/final/comparison.json) |
| TSDB head series growth (`120s` window) | +1,254 | +0 | **-100.00%** | [comparison.json](../evidence/final/comparison.json) |
| Whole-pipeline sample ingestion rate | 606.545 samples/s | 292.987 samples/s | **-51.70%** | [comparison.json](../evidence/final/comparison.json) |
| Phase 03 isolated metric-only sample rate | 606.545 samples/s | 108.584 samples/s | **-82.10%** | [phase03 comparison](../evidence/phase03-cardinality/comparison.json) |
| Loki log-content bytes (`bytes_over_time`) | 1,135,099 B | 751,989 B | **-33.75%** | [comparison.json](../evidence/final/comparison.json) |
| Alloy compressed wire bytes | 179,014 B | 111,409 B | **-37.77%** | [comparison.json](../evidence/final/comparison.json) |
| `DEBUG` heartbeats / `/health` probe logs | 192 / 420 | 0 / 0 | **-100.00%** | [logs.json](../evidence/final/logs.json) |
| Raw `email` / `card_last4` leaks | 140 / 140 | 0 / 0 (140 redacted) | **100% redacted** | [logs.json](../evidence/final/logs.json) |
| Tempo exported spans (`120s` + settle) | 3,757 | 527 | **-85.97%** | [traces.json](../evidence/final/traces.json) |
| Tempo exported span rate | 28.346 spans/s | 3.697 spans/s | **-86.96%** | [traces.json](../evidence/final/traces.json) |

*(Note: Percentage reductions above are measured telemetry volume/rate reductions, not fabricated cloud-billing dollar figures.)*

## 2. Supporting Evidence Artifacts
- **Baseline**: [evidence/baseline/](../evidence/baseline/summary.md)
- **Phase 03 (Cardinality)**: [evidence/phase03-cardinality/](../evidence/phase03-cardinality/summary.md)
- **Phase 04 (Logs & PII)**: [evidence/phase04-logs/](../evidence/phase04-logs/summary.md)
- **Phase 05 (Traces & Spanmetrics)**: [evidence/phase05-traces/](../evidence/phase05-traces/summary.md)
- **Phase 06 (Alerting)**: [evidence/phase06-alerting/](../evidence/phase06-alerting/summary.md)
- **Phase 07 (Dashboards)**: [evidence/phase07-dashboards/screenshots/](../evidence/phase07-dashboards/screenshots/)
- **Phase 08 (MCP)**: [evidence/phase08-mcp/](../evidence/phase08-mcp/summary.md)
- **Final Combined**: [evidence/final/](../evidence/final/summary.md), [financial-reconciliation.json](../evidence/final/financial-reconciliation.json), [critical-retention.json](../evidence/final/critical-retention.json), [mcp-correlation.json](../evidence/final/mcp-correlation.json), [screenshots/](../evidence/final/screenshots/)
