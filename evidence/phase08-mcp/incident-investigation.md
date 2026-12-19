# Live Incident Investigation via Official Grafana MCP (`mcp/grafana`)

- **Captured at**: 2026-12-19T09:26:06.536019+00:00
- **MCP Image**: `mcp/grafana@sha256:9362bcf6aa0e44e61f645b905cec03fb346a946a34a4dafecd7f3e28d3724014`
- **Tempo direct MCP tools**: `[]` (Tempo trace JSON retrieved via Tempo HTTP API using `trace_id` extracted from MCP `query_loki_logs`)

## 1. Healthy State Check (via MCP)
- **Alloy Up (`query_prometheus`)**: `{"data":[{"metric":{},"value":[1797672305.491,"1"]}]}`
- **Sample Ingestion Rate (`query_prometheus`)**: `{"data":[{"metric":{},"value":[1797672305.449,"278.92350771145385"]}]}`
- **Exported Span Rate (`query_prometheus`)**: `{"data":[{"metric":{},"value":[1797672305.468,"4.15583261106296"]}]}`
- **Raw Email Leaks (`query_loki_logs`)**: `{"data":[],"hints":{"summary":"The Loki query returned no log entries for the specified time range.","possibleCauses":["The stream selector labels may not match any log streams","No logs were ingested during the specified time range","The filter expression may be too restrictive","The label values in the selector may be misspelled or incorrect","Line filter expressions may be filtering out all matching logs"],"suggestedActions":["Use list_loki_label_names to verify available labels","Use list_loki_label_values to check values for specific labels","Use query_loki_stats to check if logs exist for the stream selector","Try expanding the time range to see if logs exist in a different period","Try removing pipeline stages to see if the base stream selector matches any logs","Verify regex patterns are correct - use list_loki_label_values to see actual values"],"debug":{"timeRange":"2026-12-19T08:25:05Z to 2026-12-19T09:25:05Z"}},"metadata":{"linesReturned":0,"maxLinesAllowed":5,"resultsTruncated":false,"totalLinesScanned":41838,"startTime":"2026-12-19T08:25:05Z","endTime":"2026-12-19T09:25:05Z"}}`

## 2. Live `silent_mismatch` Incident Diagnosis
- **Triggered transactions**: 10 `/pay` requests — all returned **HTTP 200** (e.g., `charged_inr=5186.97`, `settled_inr=518.7`).
- **Why HTTP 200 monitoring missed it**: Every `/pay` request succeeded with HTTP `200`, so `5xx` availability and latency alerts stayed `Normal`. Only `fintech_silent_settlement_mismatch_total` and `SILENT_SETTLEMENT_MISMATCH` / `ledger_amount_divergence` audit signals caught the 10x settlement under-posting.
- **MCP `query_prometheus` (`fintech_silent_settlement_mismatch_total`)**: `{"data":[{"metric":{"corridor":"imps"},"value":[1797672331.412,"12.000436379504707"]},{"metric":{"corridor":"upi_qr"},"value":[1797672331.412,"9.818538855958398"]},{"metric":{"corridor":"card_3ds"},"value":[1797672331.412,"3.2728462853194658"]},{"metric":{"corridor":"upi_collect"},"value":[1797672331.412,"20.72802647368995"]}]}`
- **MCP `list_alert_rules` (during fault)**: `Silent Settlement Mismatch — Critical` fired (`firing`)
- **Correlated `trace_id` (from MCP `query_loki_logs`)**: `3b25b06e2a3e21b90298e7deb4322f1d`
- **Retained Tempo Trace Inspection**: `{"trace_id": "3b25b06e2a3e21b90298e7deb4322f1d", "error": "HTTP Error 404: Not Found"}`
- **Affected Services**: `payment-gateway` (originated `settled_amount = round(amount * 0.1, 2)`) and `ledger-service` (logged `ledger_amount_divergence` `WARN`).

## 3. Recovery Verification (via MCP)
- Restored `POST /admin/fault` to `normal`.
- Verified `list_alert_rules` shows `Silent Settlement Mismatch — Critical` recovered to `inactive` (`Normal`).
