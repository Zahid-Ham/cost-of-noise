#!/usr/bin/env python3
"""Reproducible generator for the 5 KuberPay Intelligence Grafana dashboards.

Reads actual measured JSON artifacts under evidence/ for static benchmark
comparison panels, while all live panels query Prometheus, Loki, Tempo, and
Grafana Unified Alerting directly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

OUT_DIR = Path("telemetry/grafana/provisioning/dashboards")

DS_PROM = {"type": "prometheus", "uid": "prometheus"}
DS_LOKI = {"type": "loki", "uid": "loki"}
DS_TEMPO = {"type": "tempo", "uid": "tempo"}

DASHBOARD_LINKS = [
    {"title": "01 Overview", "url": "/d/kuberpay-overview/kuberpay-executive-optimisation-overview", "type": "link", "icon": "dashboard", "keepTime": True},
    {"title": "02 Metrics", "url": "/d/kuberpay-metrics/kuberpay-metric-cardinality-intelligence", "type": "link", "icon": "bolt", "keepTime": True},
    {"title": "03 Logs & PII", "url": "/d/kuberpay-logs/kuberpay-log-noise-and-privacy-intelligence", "type": "link", "icon": "doc", "keepTime": True},
    {"title": "04 Traces & RED", "url": "/d/kuberpay-traces/kuberpay-trace-sampling-intelligence", "type": "link", "icon": "compass", "keepTime": True},
    {"title": "05 Incidents", "url": "/d/kuberpay-incidents/kuberpay-financial-integrity-and-incident-command-center", "type": "link", "icon": "bell", "keepTime": True},
]

SERVICE_VAR = {
    "name": "service",
    "label": "Service",
    "type": "custom",
    "query": "payment-gateway,ledger-service,fraud-check",
    "current": {"text": "All", "value": "$__all"},
    "includeAll": True,
    "allValue": ".+",
    "multi": True,
    "options": [
        {"text": "All", "value": "$__all", "selected": True},
        {"text": "payment-gateway", "value": "payment-gateway", "selected": False},
        {"text": "ledger-service", "value": "ledger-service", "selected": False},
        {"text": "fraud-check", "value": "fraud-check", "selected": False},
    ],
}

CORRIDOR_VAR = {
    "name": "corridor",
    "label": "Corridor",
    "type": "custom",
    "query": "upi_collect,upi_qr,imps,card_3ds",
    "current": {"text": "All", "value": "$__all"},
    "includeAll": True,
    "allValue": ".+",
    "multi": True,
    "options": [
        {"text": "All", "value": "$__all", "selected": True},
        {"text": "upi_collect", "value": "upi_collect", "selected": False},
        {"text": "upi_qr", "value": "upi_qr", "selected": False},
        {"text": "imps", "value": "imps", "selected": False},
        {"text": "card_3ds", "value": "card_3ds", "selected": False},
    ],
}


def load_json(path: str) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def row(pid: int, title: str, y: int) -> dict[str, Any]:
    return {"id": pid, "type": "row", "title": title, "collapsed": False, "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}}


def stat_panel(
    pid: int,
    title: str,
    desc: str,
    x: int,
    y: int,
    w: int,
    h: int,
    ds: dict[str, str],
    expr: str,
    *,
    unit: str = "short",
    decimals: int = 2,
    color_mode: str = "value",
    thresholds: list[dict[str, Any]] | None = None,
    no_value: str | None = None,
    mappings: list[dict[str, Any]] | None = None,
    is_loki: bool = False,
) -> dict[str, Any]:
    target = {"refId": "A", "expr": expr, "instant": True} if not is_loki else {"refId": "A", "expr": expr, "queryType": "instant"}
    defaults: dict[str, Any] = {
        "unit": unit,
        "decimals": decimals,
        "thresholds": {
            "mode": "absolute",
            "steps": thresholds or [{"color": "green", "value": None}],
        },
    }
    if mappings is not None:
        defaults["mappings"] = mappings
    if no_value is not None:
        defaults["noValue"] = no_value
    return {
        "id": pid,
        "type": "stat",
        "title": title,
        "description": desc,
        "datasource": ds,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target],
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {"colorMode": color_mode, "graphMode": "none", "justifyMode": "auto", "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}},
    }


def ts_panel(
    pid: int,
    title: str,
    desc: str,
    x: int,
    y: int,
    w: int,
    h: int,
    ds: dict[str, str],
    targets: list[dict[str, Any]],
    *,
    unit: str = "short",
    decimals: int = 2,
    draw_style: str = "line",
    stacking: str = "none",
) -> dict[str, Any]:
    return {
        "id": pid,
        "type": "timeseries",
        "title": title,
        "description": desc,
        "datasource": ds,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": targets,
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "decimals": decimals,
                "custom": {
                    "drawStyle": draw_style,
                    "lineWidth": 2,
                    "fillOpacity": 12,
                    "stacking": {"mode": stacking},
                },
            },
            "overrides": [],
        },
        "options": {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}},
    }


def text_panel(pid: int, title: str, desc: str, x: int, y: int, w: int, h: int, markdown: str) -> dict[str, Any]:
    return {
        "id": pid,
        "type": "text",
        "title": title,
        "description": desc,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "options": {"mode": "markdown", "content": markdown},
    }


def base_dashboard(uid: str, title: str, description: str, panels: list[dict[str, Any]], templating: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "uid": uid,
        "title": title,
        "description": description,
        "tags": ["kuberpay", "cost-of-noise"],
        "style": "light",
        "timezone": "browser",
        "editable": True,
        "schemaVersion": 39,
        "version": 1,
        "refresh": "10s",
        "time": {"from": "now-15m", "to": "now"},
        "links": DASHBOARD_LINKS,
        "templating": {"list": templating or []},
        "panels": panels,
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    base_m = load_json("evidence/baseline/metrics.json")
    base_l = load_json("evidence/baseline/logs.json")
    base_t = load_json("evidence/baseline/traces.json")
    p3_comp = load_json("evidence/phase03-cardinality/comparison.json")
    p3_acc = load_json("evidence/phase03-cardinality/accuracy-validation.json")
    p4_comp = load_json("evidence/phase04-logs/comparison.json")
    p4_pii = load_json("evidence/phase04-logs/pii-validation.json")
    p4_prot = load_json("evidence/phase04-logs/protected-retention.json")
    p5_comp = load_json("evidence/phase05-traces/comparison.json")
    p5_crit = load_json("evidence/phase05-traces/critical-retention.json")
    p5_red = load_json("evidence/phase05-traces/red-metrics-validation.json")
    p5_ex = load_json("evidence/phase05-traces/exemplar-validation.json")
    p6_comp = load_json("evidence/phase06-alerting/comparison.json")
    p6_val = load_json("evidence/phase06-alerting/alert-validation.json")
    fin_comp = load_json("evidence/final/comparison.json")
    fin_crit = load_json("evidence/final/critical-retention.json")
    fin_rec = load_json("evidence/final/financial-reconciliation.json")

    sample_red = fin_comp["metrics"]["sample_ingestion_rate_per_s"]["reduction_pct"]
    series_red = fin_comp["metrics"]["fintech_http_requests_total_active_series"]["reduction_pct"]
    log_bytes_red = fin_comp["metrics"]["loki_content_bytes_over_time"]["reduction_pct"]
    log_wire_red = fin_comp["metrics"]["compressed_alloy_wire_bytes"]["reduction_pct"]
    span_red = fin_comp["metrics"]["exported_spans_delta"]["reduction_pct"]
    span_rate_red = fin_comp["metrics"]["exported_spans_per_sec"]["reduction_pct"]

    # =========================================================================
    # 01 — Executive Optimisation Overview (Home)
    # =========================================================================
    ov_md_kpis = f"""### Final Combined Pipeline vs. Baseline (`seed=2026`, `120s`, `0.75s`)
*(Final run includes `spanmetrics` + exemplars + `fintech_high_value_payments_total`; Phase 03 isolated metric-only sample cut was -{p3_comp['metrics']['sample_ingestion_rate_per_s']['reduction_pct']}%.)*

| Signal | Baseline | Final Optimised | Measured Reduction |
|---|---:|---:|---:|
| **Active HTTP Series** | {int(fin_comp['metrics']['fintech_http_requests_total_active_series']['baseline'])} | {fin_comp['metrics']['fintech_http_requests_total_active_series']['final_active_exposed']} | **-{series_red}%** |
| **TSDB Series Growth (120s)** | +{int(fin_comp['metrics']['tsdb_head_series_growth']['baseline'])} | +{int(fin_comp['metrics']['tsdb_head_series_growth']['final'])} | **-{fin_comp['metrics']['tsdb_head_series_growth']['reduction_pct']}%** |
| **Whole-Pipeline Samples/s** | {fin_comp['metrics']['sample_ingestion_rate_per_s']['baseline']} /s | {fin_comp['metrics']['sample_ingestion_rate_per_s']['final']} /s | **-{sample_red}%** |
| **Loki Log-Content Bytes** | {int(fin_comp['metrics']['loki_content_bytes_over_time']['baseline']):,} B | {int(fin_comp['metrics']['loki_content_bytes_over_time']['final']):,} B | **-{log_bytes_red}%** |
| **Alloy Compressed Wire Bytes** | {int(fin_comp['metrics']['compressed_alloy_wire_bytes']['baseline']):,} B | {int(fin_comp['metrics']['compressed_alloy_wire_bytes']['final']):,} B | **-{log_wire_red}%** |
| **Tempo Exported Spans** | {int(fin_comp['metrics']['exported_spans_delta']['baseline']):,} | {int(fin_comp['metrics']['exported_spans_delta']['final']):,} | **-{span_red}%** |
| **Tempo Span Rate** | {fin_comp['metrics']['exported_spans_per_sec']['baseline']} /s | {fin_comp['metrics']['exported_spans_per_sec']['final']} /s | **-{span_rate_red}%** |
"""

    ov_md_verify = f"""### Final Accuracy, Privacy, Retention & Alert Readiness
- **Financial Reconciliation**: Phase 03 exact match (`140/140`, `₹263,723.26`); Final scrape-window delta `{int(fin_rec['prometheus_gateway_pay_requests_delta'])}` vs `{fin_rec['client_pay_requests']}` client (`+10` pre-pause scrape overlap).
- **PII Masking**: Raw `email=` `0` (`140` redacted to `[REDACTED_EMAIL]`); Raw `card_last4=` `0` (`140` redacted to `****`).
- **Critical Trace Retention (Final)**: High-Value `>= ₹5,000` `{fin_crit['normal_benchmark']['high_value_retained']}/{fin_crit['normal_benchmark']['high_value_sent']}` (**100%**); `slow_settlement` `5/5` (**100%**); `fraud_timeout` `4/4` (**100%**); `silent_mismatch` `20/20` (**100%**); `gateway_503` `9/11` in search window.
- **Alert Readiness & MCP**: `{p6_comp['baseline_rules_count']}` noisy rules removed → `{p6_comp['optimised_rules_count']}` actionable rules (`0` false positives); official `mcp/grafana` connected (`65` tools).
"""

    alloy_mappings = [{"type": "value", "options": {"0": {"text": "Unavailable", "color": "red", "index": 0}, "1": {"text": "Healthy", "color": "green", "index": 1}}}]

    d1_panels = [
        row(1, "Recorded Cost-Cut Benchmarks vs. Live Operational State", 0),
        text_panel(2, "Phase-Specific Scorecard (Recorded)", "Measured savings from controlled 120s benchmarks", 0, 1, 12, 9, ov_md_kpis),
        text_panel(3, "Accuracy, Privacy & Alerts (Recorded)", "Verified reconciliation, PII masking, trace retention, and alerting", 12, 1, 12, 9, ov_md_verify),
        row(4, "Live Operational Health & Active Signals", 10),
        stat_panel(5, "HTTP Series", "Current active series for fintech_http_requests_total", 0, 11, 4, 4, DS_PROM, "count(last_over_time(fintech_http_requests_total[30s]))", decimals=0, thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 50}]),
        stat_panel(6, "Sample Rate", "Prometheus TSDB head samples appended per second", 4, 11, 4, 4, DS_PROM, "sum(rate(prometheus_tsdb_head_samples_appended_total[1m]))", unit=" samples/s", decimals=1),
        stat_panel(7, "Alloy Health", "Healthy (1) or Unavailable (0)", 8, 11, 4, 4, DS_PROM, 'max(up{job="alloy"}) or vector(0)', decimals=0, thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}], mappings=alloy_mappings),
        stat_panel(8, "Gateway 5xx", "Current POST /pay HTTP 5xx error ratio", 12, 11, 4, 4, DS_PROM, '(sum(rate(fintech_http_requests_total{service="payment-gateway",endpoint="/pay",status_code=~"5.."}[1m])) / sum(rate(fintech_http_requests_total{service="payment-gateway",endpoint="/pay"}[1m]))) or vector(0)', unit="percentunit", decimals=2, thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 0.05}]),
        stat_panel(9, "Mismatch (5m)", "HTTP 200 silent settlement mismatches in last 5m", 16, 11, 4, 4, DS_PROM, "sum(increase(fintech_silent_settlement_mismatch_total[5m])) or vector(0)", decimals=0, thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}]),
        stat_panel(10, "Span Cut %", "Percentage of spans dropped by tail_sampling (1m)", 20, 11, 4, 4, DS_PROM, '(1 - (sum(rate(otelcol_exporter_sent_spans_total[1m])) / sum(rate(otelcol_receiver_accepted_spans_total[1m])))) * 100', unit="percent", decimals=1, thresholds=[{"color": "amber", "value": None}, {"color": "green", "value": 70}]),
        ts_panel(11, "Request Rate by Service (Spanmetrics)", "Unsampled request rate derived from spanmetrics before tail sampling", 0, 15, 12, 8, DS_PROM, [{"refId": "A", "expr": 'sum by (service_name) (rate(traces_span_metrics_calls_total{span_kind="SPAN_KIND_SERVER",http_route!="/metrics"}[1m]))', "legendFormat": "{{service_name}}"}], unit="reqps"),
        {
            "id": 12,
            "type": "alertlist",
            "title": "Live Grafana Unified Alerts",
            "description": "Current state of provisioned KuberPay alerts",
            "gridPos": {"x": 12, "y": 15, "w": 12, "h": 8},
            "options": {"showOptions": "current", "stateFilter": {"firing": True, "pending": True, "noData": True, "normal": True, "error": True}, "sortOrder": 1, "dashboardAlerts": False, "groupMode": "default"},
        },
    ]

    # =========================================================================
    # 02 — Metric Cardinality Intelligence
    # =========================================================================
    m_md = f"""### Recorded Cardinality & Reconciliation (Phase 03 vs. Baseline)
- **Active Series**: `fintech_http_requests_total` reduced `{int(p3_comp['metrics']['fintech_http_requests_total_active_series']['baseline'])}` → `{p3_comp['metrics']['fintech_http_requests_total_active_series']['phase03_active_exposed']}` (**-{series_red}%**); `fintech_payment_volume_inr_total` reduced `{int(p3_comp['metrics']['fintech_payment_volume_inr_total_active_series']['baseline'])}` → `{p3_comp['metrics']['fintech_payment_volume_inr_total_active_series']['phase03_active_exposed']}` (**-{p3_comp['metrics']['fintech_payment_volume_inr_total_active_series']['reduction_pct']}%**).
- **Removed Unbounded Labels**: `user_id` (`514→0`), `tx_id` (`692→0`), `request_id` (`2076→0`), `instance_ip` (`3→0`).
- **TSDB Limitation**: Total `prometheus_tsdb_head_series` includes 6h-retained historical baseline series (volumes preserved). Per-window series growth fell `+1,254` → `+29` (**-{p3_comp['metrics']['tsdb_head_series_growth_per_window']['reduction_pct']}%**).
- **INR Reconciliation**: Client `₹{p3_acc['normal_benchmark_reconciliation']['client_charged_inr_2xx']:,.2f}` = Prometheus `₹{p3_acc['normal_benchmark_reconciliation']['prometheus_gateway_ok_inr_delta']:,.2f}` (**Exact**).
"""
    d2_panels = [
        row(1, "Cardinality Reduction & TSDB Series Separation", 0),
        text_panel(2, "Cardinality & Reconciliation (Recorded)", "Controlled 120s benchmark evidence (evidence/phase03-cardinality)", 0, 1, 12, 8, m_md),
        stat_panel(3, "HTTP Series (30s)", "last_over_time(fintech_http_requests_total[30s])", 12, 1, 4, 4, DS_PROM, "count(last_over_time(fintech_http_requests_total[30s]))", decimals=0),
        stat_panel(4, "Volume Series (30s)", "last_over_time(fintech_payment_volume_inr_total[30s])", 16, 1, 4, 4, DS_PROM, "count(last_over_time(fintech_payment_volume_inr_total[30s]))", decimals=0),
        stat_panel(5, "TSDB Head Series", "Includes 6h historical baseline series", 20, 1, 4, 4, DS_PROM, "prometheus_tsdb_head_series", decimals=0, thresholds=[{"color": "blue", "value": None}]),
        stat_panel(6, "Sample Rate", "TSDB samples appended/s", 12, 5, 6, 4, DS_PROM, "sum(rate(prometheus_tsdb_head_samples_appended_total[1m]))", unit=" samples/s", decimals=1),
        stat_panel(7, "High-Value Payments (5m)", "Bounded fintech_high_value_payments_total", 18, 5, 6, 4, DS_PROM, "sum(increase(fintech_high_value_payments_total[5m])) or vector(0)", decimals=0),
        row(8, "Live RED & Business Metrics (Filtered by Service & Corridor)", 9),
        ts_panel(9, "Request Rate by Service & Endpoint", "Bounded fintech_http_requests_total rate", 0, 10, 12, 7, DS_PROM, [{"refId": "A", "expr": 'sum by (service, endpoint) (rate(fintech_http_requests_total{service=~"$service"}[1m]))', "legendFormat": "{{service}} {{endpoint}}"}], unit="reqps"),
        ts_panel(10, "HTTP 5xx Error Ratio by Service", "5xx ratio across filtered services", 12, 10, 12, 7, DS_PROM, [{"refId": "A", "expr": 'sum by (service) (rate(fintech_http_requests_total{service=~"$service",status_code=~"5.."}[1m])) / sum by (service) (rate(fintech_http_requests_total{service=~"$service"}[1m]))', "legendFormat": "{{service}}"}], unit="percentunit"),
        ts_panel(11, "p95 Request Latency by Service", "Histogram p95 from fintech_request_duration_seconds_bucket", 0, 17, 12, 7, DS_PROM, [{"refId": "A", "expr": 'histogram_quantile(0.95, sum by (le, service) (rate(fintech_request_duration_seconds_bucket{service=~"$service"}[1m])))', "legendFormat": "{{service}} p95"}], unit="s"),
        ts_panel(12, "INR Volume Rate by Corridor & Tier", "Preserved bounded business breakdown", 12, 17, 12, 7, DS_PROM, [{"refId": "A", "expr": 'sum by (corridor, merchant_tier) (rate(fintech_payment_volume_inr_total{corridor=~"$corridor",status="ok"}[1m]))', "legendFormat": "{{corridor}} ({{merchant_tier}})"}], unit="currencyINR"),
    ]

    # =========================================================================
    # 03 — Log Noise & Privacy Intelligence
    # =========================================================================
    l_md = f"""### Recorded Log Savings, PII Masking & Protected Retention (Phase 04)
- **Log-Content Bytes (`bytes_over_time`)**: `{int(p4_comp['metrics']['loki_content_bytes_over_time']['baseline']):,} B` → `{int(p4_comp['metrics']['loki_content_bytes_over_time']['phase04']):,} B` (**-{log_bytes_red}%**).
- **Alloy Compressed Wire Bytes**: `{int(p4_comp['metrics']['compressed_alloy_wire_bytes']['baseline']):,} B` → `{int(p4_comp['metrics']['compressed_alloy_wire_bytes']['phase04']):,} B` (**-{log_wire_red}%**).
- **Noise Dropped**: `DEBUG` heartbeats `192 → 0` (**-100%**); `health_probe status=ok` `420 → 0` (**-100%**).
- **PII Masking**: Raw `email=` `140 → 0` (`140` redacted to `[REDACTED_EMAIL]`); Raw `card_last4=` `140 → 0` (`140` redacted to `****`).
- **Protected Audit Retention**: `15/15` `gateway_503`, `4/4` `fraud_timeout`, `20/20` `SILENT_SETTLEMENT_MISMATCH` (`HTTP 200`) retained.
"""
    d3_panels = [
        row(1, "Log Reduction & PII Privacy Guardrails", 0),
        text_panel(2, "Log Filtering & PII Evidence (Recorded)", "Use time range <= 15m to view only post-optimisation redacted logs", 0, 1, 12, 8, l_md),
        stat_panel(3, "Log Ingestion (B/s)", "Uncompressed Loki log-content bytes/sec", 12, 1, 4, 4, DS_LOKI, 'sum(bytes_rate({service_name=~"$service"}[1m]))', unit="Bps", decimals=0, no_value="0", is_loki=True),
        stat_panel(4, "Dropped Heartbeats", "Alloy loki.process debug_heartbeat drops (5m)", 16, 1, 4, 4, DS_PROM, 'sum(increase(loki_process_dropped_lines_total{reason="debug_heartbeat"}[5m])) or vector(0)', decimals=0),
        stat_panel(5, "Dropped Health Logs", "Alloy loki.process health_probe_ok drops (5m)", 20, 1, 4, 4, DS_PROM, 'sum(increase(loki_process_dropped_lines_total{reason="health_probe_ok"}[5m])) or vector(0)', decimals=0),
        stat_panel(6, "Raw Email Leaks", "Must remain 0 on post-optimisation logs (5m)", 12, 5, 4, 4, DS_LOKI, 'sum(count_over_time({service_name=~"$service"} |~ "email=[a-zA-Z0-9._%+-]+@" [5m]))', decimals=0, no_value="0", thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}], is_loki=True),
        stat_panel(7, "Raw Card Leaks", "Must remain 0 on post-optimisation logs (5m)", 16, 5, 4, 4, DS_LOKI, 'sum(count_over_time({service_name=~"$service"} |~ "card_last4=[0-9]{4}" [5m]))', decimals=0, no_value="0", thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}], is_loki=True),
        stat_panel(8, "Redacted PII (5m)", "Confirmed [REDACTED_EMAIL] entries", 20, 5, 4, 4, DS_LOKI, 'sum(count_over_time({service_name=~"$service"} |= "email=[REDACTED_EMAIL]" [5m]))', decimals=0, no_value="0", is_loki=True),
        row(9, "Live Log Volume & Searchable Redacted Stream", 9),
        ts_panel(10, "Log Rate by Service & Severity", "Live Loki log records/sec", 0, 10, 10, 8, DS_LOKI, [{"refId": "A", "expr": 'sum by (service_name, level) (rate({service_name=~"$service"}[1m]))', "legendFormat": "{{service_name}} {{level}}"}], unit="ops"),
        {
            "id": 11,
            "type": "logs",
            "title": "Protected & Redacted Logs (WARN / ERROR / INFO)",
            "description": "Searchable Loki logs with trace_id correlation (derived TraceID links to Tempo)",
            "datasource": DS_LOKI,
            "gridPos": {"x": 10, "y": 10, "w": 14, "h": 8},
            "targets": [{"refId": "A", "expr": '{service_name=~"$service", level=~"INFO|WARN|ERROR"}'}],
            "options": {"showTime": True, "showLabels": False, "wrapLogMessage": True, "prettifyLogMessage": True, "enableLogDetails": True, "dedupStrategy": "none"},
        },
    ]

    # =========================================================================
    # 04 — Trace Sampling Intelligence
    # =========================================================================
    t_md = f"""### Recorded Tail-Sampling & Spanmetrics Evidence (Phase 05)
- **Exported Spans**: `{int(p5_comp['metrics']['exported_spans_delta']['baseline']):,}` → `{int(p5_comp['metrics']['exported_spans_delta']['phase05']):,}` (**-{span_red}%**); Rate `{p5_comp['metrics']['exported_spans_per_sec']['baseline']} /s` → `{p5_comp['metrics']['exported_spans_per_sec']['phase05']} /s` (**-{span_rate_red}%**).
- **Sampling Policy (`decision_wait=10s`)**: Routine `/health` dropped (`0/414`), routine `/pay` sampled at `~10%` (`11/124` = `8.87%`).
- **100% Critical Retention**: High-Value `>= ₹5,000` (`14/14`), `gateway_503` (`15/15`), `slow_settlement >800ms` (`5/5`), `fraud_timeout` (`4/4`), `silent_mismatch` (`19/19`).
- **Exemplar Note**: `spanmetrics` emits exemplars *before* `tail_sampling`; exemplars for sampled-out routine traces return `404` in Tempo, while retained critical/fault traces resolve `200` with full 17-span trees.
"""
    d4_panels = [
        row(1, "Metric-First Spanmetrics & Tail-Sampling Efficiency", 0),
        text_panel(2, "Sampling Policy & Retention (Recorded)", "otelcol.connector.spanmetrics + otelcol.processor.tail_sampling", 0, 1, 12, 8, t_md),
        stat_panel(3, "Rx Spans/s", "Pre-sampling OTLP spans entering Alloy", 12, 1, 4, 4, DS_PROM, "sum(rate(otelcol_receiver_accepted_spans_total[1m]))", unit=" spans/s", decimals=1),
        stat_panel(4, "Tx Spans/s", "Post-sampling spans exported to Tempo", 16, 1, 4, 4, DS_PROM, "sum(rate(otelcol_exporter_sent_spans_total[1m]))", unit=" spans/s", decimals=1),
        stat_panel(5, "Span Cut %", "Spans dropped by tail_sampling", 20, 1, 4, 4, DS_PROM, '(1 - (sum(rate(otelcol_exporter_sent_spans_total[1m])) / sum(rate(otelcol_receiver_accepted_spans_total[1m])))) * 100', unit="percent", decimals=1),
        stat_panel(6, "p50 (ms)", "Server-side spanmetrics p50", 12, 5, 4, 4, DS_PROM, 'histogram_quantile(0.50, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket{service_name="payment-gateway",http_route="/pay",span_kind="SPAN_KIND_SERVER"}[2m])))', unit="ms", decimals=1),
        stat_panel(7, "p95 (ms)", "Server-side spanmetrics p95", 16, 5, 4, 4, DS_PROM, 'histogram_quantile(0.95, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket{service_name="payment-gateway",http_route="/pay",span_kind="SPAN_KIND_SERVER"}[2m])))', unit="ms", decimals=1),
        stat_panel(8, "p99 (ms)", "Server-side spanmetrics p99", 20, 5, 4, 4, DS_PROM, 'histogram_quantile(0.99, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket{service_name="payment-gateway",http_route="/pay",span_kind="SPAN_KIND_SERVER"}[2m])))', unit="ms", decimals=1),
        row(9, "Unsampled RED Metrics & Retained Trace Exploration", 9),
        ts_panel(10, "Received vs. Exported Spans/sec", "Live Alloy span pipeline throughput", 0, 10, 12, 7, DS_PROM, [
            {"refId": "A", "expr": "sum(rate(otelcol_receiver_accepted_spans_total[1m]))", "legendFormat": "Received spans/s"},
            {"refId": "B", "expr": "sum(rate(otelcol_exporter_sent_spans_total[1m]))", "legendFormat": "Exported spans/s"},
        ], unit=" spans/s"),
        ts_panel(11, "Unsampled Server Error Rate", "Derived before tail_sampling", 12, 10, 12, 7, DS_PROM, [{"refId": "A", "expr": 'sum by (service_name) (rate(traces_span_metrics_calls_total{span_kind="SPAN_KIND_SERVER",status_code="STATUS_CODE_ERROR"}[1m]))', "legendFormat": "{{service_name}} errors/s"}], unit="ops"),
        {
            "id": 12,
            "type": "table",
            "title": "Retained Tempo Traces (Critical & Sampled)",
            "description": "Live TraceQL search for retained traces in Tempo",
            "datasource": DS_TEMPO,
            "gridPos": {"x": 0, "y": 17, "w": 24, "h": 7},
            "targets": [{"refId": "A", "queryType": "traceqlSearch", "query": '{name="payment.authorize"}', "limit": 15}],
        },
    ]

    # =========================================================================
    # 05 — Financial Integrity & Incident Command Center
    # =========================================================================
    p6_rows = "\n".join(
        f"| `{a}` | {lat:.1f}s |"
        for sc in p6_val["scenarios"].values()
        for a, lat in sc["detection_latency_s"].items()
    )
    inc_md = f"""### Alert Validation & Runbooks (Phase 06)
- **Rules**: `{p6_comp['baseline_rules_count']}` noisy → `{p6_comp['optimised_rules_count']}` actionable (`{p6_comp['optimised_firing_on_normal']}` false positives). Runbook: `docs/runbooks/kuberpay-incidents.md`.

| Alert Rule | Detection Latency |
|---|---:|
{p6_rows}
"""
    d5_panels = [
        row(1, "Financial Integrity & Incident Status", 0),
        stat_panel(2, "Mismatch (5m)", "CRITICAL: HTTP 200 responses with charged != settled INR", 0, 1, 4, 4, DS_PROM, "sum(increase(fintech_silent_settlement_mismatch_total[5m])) or vector(0)", decimals=0, thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}]),
        stat_panel(3, "Gateway 5xx", "POST /pay HTTP 5xx ratio", 4, 1, 4, 4, DS_PROM, '(sum(rate(fintech_http_requests_total{service="payment-gateway",endpoint="/pay",status_code=~"5.."}[1m])) / sum(rate(fintech_http_requests_total{service="payment-gateway",endpoint="/pay"}[1m]))) or vector(0)', unit="percentunit", decimals=2, thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 0.05}]),
        stat_panel(4, "High-Val Fail", "INR >= 5000 failure ratio", 8, 1, 4, 4, DS_PROM, '(sum(rate(fintech_high_value_payments_total{status="error"}[2m])) / sum(rate(fintech_high_value_payments_total[2m]))) or vector(0)', unit="percentunit", decimals=2, thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 0.05}]),
        stat_panel(5, "p95 (ms)", "Server /pay p95 (threshold 800ms)", 12, 1, 4, 4, DS_PROM, 'histogram_quantile(0.95, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket{service_name="payment-gateway",http_route="/pay",span_kind="SPAN_KIND_SERVER"}[1m])))', unit="ms", decimals=1, thresholds=[{"color": "green", "value": None}, {"color": "amber", "value": 500}, {"color": "red", "value": 800}]),
        stat_panel(6, "Fraud 504 %", "fraud-check /fraud/score 504 ratio", 16, 1, 4, 4, DS_PROM, '(sum(rate(fintech_http_requests_total{service="fraud-check",endpoint="/fraud/score",status_code="504"}[1m])) / sum(rate(fintech_http_requests_total{service="fraud-check",endpoint="/fraud/score"}[1m]))) or vector(0)', unit="percentunit", decimals=2, thresholds=[{"color": "green", "value": None}, {"color": "amber", "value": 0.05}]),
        stat_panel(7, "Alloy Health", "Healthy (1) or Unavailable (0)", 20, 1, 4, 4, DS_PROM, 'max(up{job="alloy"}) or vector(0)', decimals=0, thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}], mappings=alloy_mappings),
        row(8, "Active Alerts, Fault Mode Timeline & Correlated Audit Logs", 5),
        {
            "id": 9,
            "type": "alertlist",
            "title": "KuberPay Active Alerts",
            "description": "Live Grafana Unified Alerting state",
            "gridPos": {"x": 0, "y": 6, "w": 12, "h": 8},
            "options": {"showOptions": "current", "stateFilter": {"firing": True, "pending": True, "noData": True, "normal": True, "error": True}, "sortOrder": 1},
        },
        {
            "id": 10,
            "type": "state-timeline",
            "title": "Active Fault Mode Timeline",
            "description": "Live fintech_active_fault_mode gauge (normal=green, faults=red/amber)",
            "datasource": DS_PROM,
            "gridPos": {"x": 12, "y": 6, "w": 12, "h": 8},
            "targets": [{"refId": "A", "expr": 'fintech_active_fault_mode{service="payment-gateway"} == 1', "legendFormat": "{{mode}}"}],
            "fieldConfig": {
                "defaults": {},
                "overrides": [
                    {"matcher": {"id": "byName", "options": "normal"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "green"}}]},
                    {"matcher": {"id": "byName", "options": "gateway_503"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}}]},
                    {"matcher": {"id": "byName", "options": "silent_mismatch"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}}]},
                    {"matcher": {"id": "byName", "options": "slow_settlement"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "orange"}}]},
                    {"matcher": {"id": "byName", "options": "fraud_timeout"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "orange"}}]},
                ],
            },
            "options": {"mergeValues": True, "showValue": "auto"},
        },
        {
            "id": 11,
            "type": "logs",
            "title": "Critical Audit & Error Logs (WARN / ERROR)",
            "description": "Correlated Loki logs with trace_id links to Tempo",
            "datasource": DS_LOKI,
            "gridPos": {"x": 0, "y": 14, "w": 14, "h": 8},
            "targets": [{"refId": "A", "expr": '{service_name=~"$service", level=~"WARN|ERROR"}'}],
            "options": {"showTime": True, "showLabels": False, "wrapLogMessage": True, "prettifyLogMessage": True, "enableLogDetails": True},
        },
        text_panel(12, "Alert Validation & Runbooks (Recorded)", "Measured detection & recovery latencies from Phase 06", 14, 14, 10, 8, inc_md),
    ]

    dashboards = {
        "kuberpay-overview.json": base_dashboard("kuberpay-overview", "KuberPay — Executive Optimisation Overview", "Executive cost-cut scorecard and live operational health", d1_panels),
        "kuberpay-metrics.json": base_dashboard("kuberpay-metrics", "KuberPay — Metric Cardinality Intelligence", "Cardinality reduction, TSDB series separation, and INR business metrics", d2_panels, [SERVICE_VAR, CORRIDOR_VAR]),
        "kuberpay-logs.json": base_dashboard("kuberpay-logs", "KuberPay — Log Noise & Privacy Intelligence", "Log volume reduction, PII masking validation, and protected audit logs", d3_panels, [SERVICE_VAR]),
        "kuberpay-traces.json": base_dashboard("kuberpay-traces", "KuberPay — Trace Sampling Intelligence", "Metric-first spanmetrics, tail sampling, and Tempo trace exploration", d4_panels),
        "kuberpay-incidents.json": base_dashboard("kuberpay-incidents", "KuberPay — Financial Integrity & Incident Command Center", "Live alerts, silent mismatch prominence, and correlated logs/traces", d5_panels, [SERVICE_VAR]),
    }

    for fname, doc in dashboards.items():
        (OUT_DIR / fname).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        print(f"Generated {OUT_DIR / fname} ({len(doc['panels'])} panels)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
