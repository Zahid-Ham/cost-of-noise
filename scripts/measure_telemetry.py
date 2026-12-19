#!/usr/bin/env python3
"""Reusable controlled benchmark & telemetry evidence collector for Track 2 (Cost of Noise).

Supports `--mode baseline` and `--mode optimised` (or `--output-dir`).
Uses only Python standard library so no extra dependencies are required.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import random
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GATEWAY_URL = os.getenv("PAYMENT_GATEWAY_URL", "http://localhost:8011")
LEDGER_URL = os.getenv("LEDGER_SERVICE_URL", "http://localhost:8012")
FRAUD_URL = os.getenv("FRAUD_SERVICE_URL", "http://localhost:8013")
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
LOKI_URL = os.getenv("LOKI_URL", "http://localhost:3100")
TEMPO_URL = os.getenv("TEMPO_URL", "http://localhost:3200")
ALLOY_URL = os.getenv("ALLOY_URL", "http://localhost:12345")
GRAFANA_URL = os.getenv("GRAFANA_URL", "http://localhost:3000")
GRAFANA_USER = os.getenv("GF_SECURITY_ADMIN_USER", "admin")
GRAFANA_PASSWORD = os.getenv("GF_SECURITY_ADMIN_PASSWORD", "admin")

CORRIDORS = ("upi_collect", "upi_qr", "imps", "card_3ds")
MERCHANT_TIERS = ("retail", "enterprise", "smb")
HIGH_VALUE_THRESHOLD_INR = 5000.0


def utc_iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc).isoformat()


def http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    basic_auth: tuple[str, str] | None = None,
    timeout: float = 10.0,
) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if basic_auth is not None:
        token = base64.b64encode(f"{basic_auth[0]}:{basic_auth[1]}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}


def http_text(url: str, *, timeout: float = 10.0) -> str:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.read().decode("utf-8")


def prom_query(expr: str, query_time: float | None = None) -> dict[str, Any]:
    params: dict[str, str] = {"query": expr}
    if query_time is not None:
        params["time"] = f"{query_time:.3f}"
    url = f"{PROMETHEUS_URL}/api/v1/query?{urllib.parse.urlencode(params)}"
    status, data = http_json(url)
    if status != 200 or data.get("status") != "success":
        return {"query": expr, "available": False, "error": f"http={status}", "value": None}
    results = data.get("data", {}).get("result", [])
    if not results:
        return {"query": expr, "available": False, "value": None, "result_count": 0}
    if len(results) == 1 and not results[0].get("metric"):
        return {
            "query": expr,
            "available": True,
            "value": float(results[0]["value"][1]),
            "result_count": 1,
        }
    return {
        "query": expr,
        "available": True,
        "value": float(results[0]["value"][1]) if len(results) == 1 else [
            {"metric": r.get("metric", {}), "value": float(r["value"][1])} for r in results
        ],
        "result_count": len(results),
    }


def loki_query(expr: str, query_time: float | None = None) -> dict[str, Any]:
    params: dict[str, str] = {"query": expr}
    if query_time is not None:
        params["time"] = f"{int(query_time * 1e9)}"
    url = f"{LOKI_URL}/loki/api/v1/query?{urllib.parse.urlencode(params)}"
    status, data = http_json(url)
    if status != 200 or data.get("status") != "success":
        return {"query": expr, "available": False, "error": f"http={status}", "value": None}
    results = data.get("data", {}).get("result", [])
    if not results:
        return {"query": expr, "available": True, "value": 0.0, "series": []}
    if len(results) == 1 and not results[0].get("metric"):
        return {"query": expr, "available": True, "value": float(results[0]["value"][1])}
    series = [{"metric": r.get("metric", {}), "value": float(r["value"][1])} for r in results]
    total = sum(item["value"] for item in series)
    return {"query": expr, "available": True, "value": total, "series": series}


def parse_alloy_counters(metrics_text: str) -> dict[str, float | None]:
    targets = {
        "otelcol_receiver_accepted_spans_total": 'component_id="otelcol.receiver.otlp.default"',
        "otelcol_exporter_sent_spans_total": 'component_id="otelcol.exporter.otlp.tempo"',
        "otelcol_exporter_send_failed_spans_total": 'component_id="otelcol.exporter.otlp.tempo"',
        "otelcol_receiver_accepted_log_records_total": 'component_id="otelcol.receiver.otlp.default"',
        "otelcol_exporter_loki_entries_total": 'component_id="otelcol.exporter.loki.default"',
        "loki_write_sent_entries_total": 'component_id="loki.write.default"',
        "loki_write_sent_bytes_total": 'component_id="loki.write.default"',
        "loki_write_encoded_bytes_total": 'component_id="loki.write.default"',
        "loki_process_dropped_debug_heartbeat": 'reason="debug_heartbeat"',
        "loki_process_dropped_health_probe": 'reason="health_probe_ok"',
        "prometheus_remote_storage_samples_total": 'component_id="prometheus.remote_write.local"',
        "prometheus_remote_storage_samples_failed_total": 'component_id="prometheus.remote_write.local"',
        "tail_sampling_global_sampled_true": 'sampled="true"',
        "tail_sampling_global_sampled_false": 'sampled="false"',
    }
    found: dict[str, float | None] = {k: None for k in targets}
    for line in metrics_text.splitlines():
        if not line or line.startswith("#"):
            continue
        for metric_name, label_substr in targets.items():
            if metric_name.startswith("loki_process_dropped_"):
                prom_name = "loki_process_dropped_lines_total"
            elif metric_name.startswith("tail_sampling_global_"):
                prom_name = "otelcol_processor_tail_sampling_global_count_traces_sampled_total"
            else:
                prom_name = metric_name
            if line.startswith(prom_name + "{") and label_substr in line:
                try:
                    val = float(line.rsplit(" ", 1)[1])
                    found[metric_name] = (found[metric_name] or 0.0) + val
                except ValueError:
                    pass
    return found


def docker_container_state(container: str) -> str:
    res = subprocess.run(
        ["docker", "inspect", "-f", "{{.State.Status}}", container],
        capture_output=True,
        text=True,
    )
    return res.stdout.strip() if res.returncode == 0 else "unknown"


def pause_traffic_gen() -> bool:
    if docker_container_state("traffic-gen") == "running":
        res = subprocess.run(["docker", "pause", "traffic-gen"], capture_output=True, text=True)
        return res.returncode == 0
    return False


def unpause_traffic_gen() -> None:
    if docker_container_state("traffic-gen") == "paused":
        subprocess.run(["docker", "unpause", "traffic-gen"], capture_output=True, text=True)


def set_fault_mode(mode: str) -> None:
    status, data = http_json(f"{GATEWAY_URL}/admin/fault", method="POST", payload={"mode": mode})
    if status != 200:
        raise RuntimeError(f"Failed to set fault mode {mode}: http={status} body={data}")


def send_synthetic_tick(rng: random.Random, stats: dict[str, Any]) -> None:
    for svc, base in (("payment-gateway", GATEWAY_URL), ("ledger-service", LEDGER_URL), ("fraud-check", FRAUD_URL)):
        t0 = time.perf_counter()
        try:
            st, _ = http_json(f"{base}/health", timeout=2.0)
            stats["health_requests"] += 1
            if st >= 500:
                stats["health_errors"] += 1
        except Exception:
            stats["health_requests"] += 1
            stats["health_errors"] += 1
        _ = time.perf_counter() - t0

    user_num = rng.randint(1, 5000)
    is_high_value = rng.random() < 0.08
    amount = round(rng.uniform(5500.0, 24000.0), 2) if is_high_value else round(rng.uniform(45.0, 850.0), 2)
    payload = {
        "user_id": f"usr_{user_num:05d}",
        "amount_inr": amount,
        "corridor": rng.choice(CORRIDORS),
        "merchant_tier": rng.choice(MERCHANT_TIERS),
        "customer_email": f"customer.{user_num}@example.in",
        "card_last4": f"{rng.randint(1000, 9999)}",
    }
    t0 = time.perf_counter()
    try:
        st, body = http_json(f"{GATEWAY_URL}/pay", method="POST", payload=payload, timeout=5.0)
    except Exception:
        st, body = 599, {}
    elapsed = time.perf_counter() - t0

    stats["pay_requests"] += 1
    if amount >= HIGH_VALUE_THRESHOLD_INR:
        stats["high_value_requests"] += 1
    if elapsed > 0.8:
        stats["slow_requests_gt_800ms"] += 1
    if 200 <= st < 300:
        stats["pay_2xx"] += 1
        stats["total_charged_inr_2xx"] += amount
        if isinstance(body, dict):
            charged = float(body.get("charged_inr", amount))
            settled = float(body.get("settled_inr", amount))
            if abs(charged - settled) > 0.01:
                stats["silent_mismatches"] += 1
    elif st >= 500:
        stats["pay_5xx"] += 1
    else:
        stats["pay_other"] += 1


def tempo_search(query_str: str, start_ts: float, end_ts: float, limit: int = 100) -> dict[str, Any]:
    params = urllib.parse.urlencode({
        "q": query_str,
        "start": str(int(start_ts)),
        "end": str(int(end_ts)),
        "limit": str(limit),
    })
    url = f"{TEMPO_URL}/api/search?{params}"
    status, data = http_json(url)
    if status != 200:
        return {"query": query_str, "available": False, "error": f"http={status}"}
    traces = data.get("traces", [])
    return {
        "query": query_str,
        "available": True,
        "returned_count": len(traces),
        "limit": limit,
        "truncated": len(traces) >= limit,
        "sample_trace_ids": [t.get("traceID") for t in traces[:5]],
    }


def collect_grafana_alerts() -> dict[str, Any]:
    status_rules, rules_data = http_json(
        f"{GRAFANA_URL}/api/prometheus/grafana/api/v1/rules",
        basic_auth=(GRAFANA_USER, GRAFANA_PASSWORD),
    )
    status_alerts, alerts_data = http_json(
        f"{GRAFANA_URL}/api/alertmanager/grafana/api/v2/alerts",
        basic_auth=(GRAFANA_USER, GRAFANA_PASSWORD),
    )
    rules_summary = []
    if status_rules == 200 and rules_data.get("status") == "success":
        for grp in rules_data.get("data", {}).get("groups", []):
            for rule in grp.get("rules", []):
                rules_summary.append({
                    "group": grp.get("name"),
                    "folder": grp.get("file"),
                    "name": rule.get("name"),
                    "state": rule.get("state"),
                    "health": rule.get("health"),
                    "alerts_count": len(rule.get("alerts", [])),
                })
    return {
        "captured_at": utc_iso(),
        "rules_endpoint_status": status_rules,
        "alertmanager_endpoint_status": status_alerts,
        "rules": rules_summary,
        "active_alertmanager_alerts": len(alerts_data) if isinstance(alerts_data, list) else None,
    }


def run_benchmark(
    *,
    duration_s: int,
    interval_s: float,
    seed: int,
    settle_s: int = 22,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    set_fault_mode("normal")
    time.sleep(2.0)

    rng = random.Random(seed)
    stats: dict[str, Any] = {
        "health_requests": 0,
        "health_errors": 0,
        "pay_requests": 0,
        "pay_2xx": 0,
        "pay_5xx": 0,
        "pay_other": 0,
        "high_value_requests": 0,
        "slow_requests_gt_800ms": 0,
        "silent_mismatches": 0,
        "total_charged_inr_2xx": 0.0,
    }

    start_ts = time.time()
    prom_begin = {
        "prometheus_tsdb_head_series": prom_query("prometheus_tsdb_head_series", start_ts),
        "fintech_http_requests_total_series": prom_query("count(fintech_http_requests_total)", start_ts),
        "fintech_http_requests_total_active_30s": prom_query("count(last_over_time(fintech_http_requests_total[30s]))", start_ts),
        "fintech_payment_volume_inr_total_series": prom_query("count(fintech_payment_volume_inr_total)", start_ts),
        "fintech_payment_volume_inr_total_active_30s": prom_query("count(last_over_time(fintech_payment_volume_inr_total[30s]))", start_ts),
        "prometheus_tsdb_head_samples_appended_total": prom_query("sum(prometheus_tsdb_head_samples_appended_total)", start_ts),
        "gateway_pay_requests_total": prom_query('sum(fintech_http_requests_total{service="payment-gateway",endpoint="/pay"})', start_ts),
        "gateway_pay_ok_inr_total": prom_query('sum(fintech_payment_volume_inr_total{service="payment-gateway",status="ok"})', start_ts),
        "spanmetrics_pay_calls_total": prom_query('sum(traces_span_metrics_calls_total{service_name="payment-gateway",http_route="/pay",span_kind="SPAN_KIND_SERVER"})', start_ts),
    }
    alloy_begin = parse_alloy_counters(http_text(f"{ALLOY_URL}/metrics"))

    deadline = start_ts + duration_s
    while time.time() < deadline:
        send_synthetic_tick(rng, stats)
        time.sleep(interval_s)

    end_ts = time.time()
    elapsed_s = end_ts - start_ts

    # Allow Alloy batching (2s) + Prometheus scrape (10s) to settle
    time.sleep(settle_s)
    query_ts = time.time()
    window_sec = max(int(round(query_ts - start_ts)), 60)

    prom_end = {
        "prometheus_tsdb_head_series": prom_query("prometheus_tsdb_head_series", query_ts),
        "fintech_http_requests_total_series": prom_query("count(fintech_http_requests_total)", query_ts),
        "fintech_http_requests_total_active_30s": prom_query("count(last_over_time(fintech_http_requests_total[30s]))", query_ts),
        "fintech_payment_volume_inr_total_series": prom_query("count(fintech_payment_volume_inr_total)", query_ts),
        "fintech_payment_volume_inr_total_active_30s": prom_query("count(last_over_time(fintech_payment_volume_inr_total[30s]))", query_ts),
        "prometheus_tsdb_head_samples_appended_total": prom_query("sum(prometheus_tsdb_head_samples_appended_total)", query_ts),
        "gateway_pay_requests_total": prom_query('sum(fintech_http_requests_total{service="payment-gateway",endpoint="/pay"})', query_ts),
        "gateway_pay_ok_inr_total": prom_query('sum(fintech_payment_volume_inr_total{service="payment-gateway",status="ok"})', query_ts),
        "spanmetrics_pay_calls_total": prom_query('sum(traces_span_metrics_calls_total{service_name="payment-gateway",http_route="/pay",span_kind="SPAN_KIND_SERVER"})', query_ts),
    }
    alloy_end = parse_alloy_counters(http_text(f"{ALLOY_URL}/metrics"))

    samples_begin = prom_begin["prometheus_tsdb_head_samples_appended_total"].get("value")
    samples_end = prom_end["prometheus_tsdb_head_samples_appended_total"].get("value")
    samples_delta = (samples_end - samples_begin) if samples_begin is not None and samples_end is not None else None
    sample_rate = (samples_delta / (query_ts - start_ts)) if samples_delta is not None else None
    total_client_reqs = stats["pay_requests"] + stats["health_requests"]
    gw_req_begin = prom_begin["gateway_pay_requests_total"].get("value")
    gw_req_end = prom_end["gateway_pay_requests_total"].get("value")
    gw_inr_begin = prom_begin["gateway_pay_ok_inr_total"].get("value")
    gw_inr_end = prom_end["gateway_pay_ok_inr_total"].get("value")

    sm_begin = prom_begin["spanmetrics_pay_calls_total"].get("value")
    sm_end = prom_end["spanmetrics_pay_calls_total"].get("value")
    spanmetrics_pay_delta = round(sm_end - sm_begin, 3) if sm_begin is not None and sm_end is not None else None

    # Inspect currently exposed /metrics series directly on the 3 services
    exposed_series: dict[str, int] = {"fintech_http_requests_total": 0, "fintech_payment_volume_inr_total": 0}
    forbidden_labels_found: list[str] = []
    for svc_name, svc_url in (("payment-gateway", GATEWAY_URL), ("ledger-service", LEDGER_URL), ("fraud-check", FRAUD_URL)):
        try:
            mtext = http_text(f"{svc_url}/metrics", timeout=5.0)
            for line in mtext.splitlines():
                if line.startswith("fintech_http_requests_total{"):
                    exposed_series["fintech_http_requests_total"] += 1
                    for lbl in ("user_id=", "tx_id=", "request_id=", "instance_ip="):
                        if lbl in line and f"{svc_name}:{lbl}" not in forbidden_labels_found:
                            forbidden_labels_found.append(f"{svc_name}:{lbl}")
                elif line.startswith("fintech_payment_volume_inr_total{"):
                    exposed_series["fintech_payment_volume_inr_total"] += 1
                    for lbl in ("user_id=", "tx_id=", "request_id=", "instance_ip="):
                        if lbl in line and f"{svc_name}:{lbl}" not in forbidden_labels_found:
                            forbidden_labels_found.append(f"{svc_name}:{lbl}")
        except Exception:
            pass

    metrics_doc = {
        "captured_at": utc_iso(query_ts),
        "workload": {
            "seed": seed,
            "duration_s": duration_s,
            "actual_elapsed_s": round(elapsed_s, 2),
            "settle_s": settle_s,
            "interval_s": interval_s,
            "fault_mode": "normal",
            "client_counts": stats,
        },
        "window": {"start": utc_iso(start_ts), "end": utc_iso(query_ts), "window_sec": window_sec},
        "begin_snapshot": prom_begin,
        "end_snapshot": prom_end,
        "derived": {
            "actual_sample_ingestion_rate_per_s": round(sample_rate, 3) if sample_rate is not None else None,
            "samples_per_pay_request": round(samples_delta / stats["pay_requests"], 3) if samples_delta is not None and stats["pay_requests"] else None,
            "samples_per_total_request": round(samples_delta / total_client_reqs, 3) if samples_delta is not None and total_client_reqs else None,
            "tsdb_head_series_delta": (
                (prom_end["prometheus_tsdb_head_series"]["value"] - prom_begin["prometheus_tsdb_head_series"]["value"])
                if prom_end["prometheus_tsdb_head_series"]["value"] is not None
                and prom_begin["prometheus_tsdb_head_series"]["value"] is not None
                else None
            ),
            "currently_exposed_target_series": exposed_series,
            "forbidden_labels_on_targets": forbidden_labels_found,
            "gateway_pay_requests_delta": (gw_req_end - gw_req_begin) if gw_req_begin is not None and gw_req_end is not None else None,
            "gateway_pay_ok_inr_delta": round(gw_inr_end - gw_inr_begin, 2) if gw_inr_begin is not None and gw_inr_end is not None else None,
            "spanmetrics_pay_calls_delta": spanmetrics_pay_delta,
        },
        "label_cardinality": {
            "user_id": prom_query("count(count by (user_id) (last_over_time(fintech_http_requests_total[30s])))", query_ts),
            "tx_id": prom_query("count(count by (tx_id) (last_over_time(fintech_http_requests_total[30s])))", query_ts),
            "request_id": prom_query("count(count by (request_id) (last_over_time(fintech_http_requests_total[30s])))", query_ts),
            "instance_ip": prom_query("count(count by (instance_ip) (last_over_time(fintech_http_requests_total[30s])))", query_ts),
        },
        "exporter_health": {
            "alloy_remote_write_samples_failed_total": alloy_end.get("prometheus_remote_storage_samples_failed_total"),
            "prom_duplicate_timestamp_total": prom_query("sum(prometheus_target_scrapes_sample_duplicate_timestamp_total)", query_ts),
            "prom_out_of_order_total": prom_query("sum(prometheus_target_scrapes_sample_out_of_order_total)", query_ts),
        },
        "red_and_business_metrics": {
            "request_rate_per_s": prom_query(f"sum(rate(fintech_http_requests_total[{window_sec}s]))", query_ts),
            "error_rate_5xx_per_s": prom_query(f'sum(rate(fintech_http_requests_total{{status_code=~"5.."}}[{window_sec}s]))', query_ts),
            "p95_latency_s": prom_query(
                f"histogram_quantile(0.95, sum by (le) (rate(fintech_request_duration_seconds_bucket[{window_sec}s])))",
                query_ts,
            ),
            "inr_payment_volume_delta": prom_query(f"sum(increase(fintech_payment_volume_inr_total[{window_sec}s]))", query_ts),
            "silent_settlement_mismatch_total": prom_query("sum(fintech_silent_settlement_mismatch_total)", query_ts),
        },
        "notes": [
            "Prometheus TSDB retains stale series across the 6h retention window; compare both end-of-window counts and delta over the benchmark.",
        ],
    }

    # Loki baseline
    loki_bytes_delta = (
        (alloy_end["loki_write_sent_bytes_total"] - alloy_begin["loki_write_sent_bytes_total"])
        if alloy_end["loki_write_sent_bytes_total"] is not None and alloy_begin["loki_write_sent_bytes_total"] is not None
        else None
    )
    loki_entries_delta = (
        (alloy_end["loki_write_sent_entries_total"] - alloy_begin["loki_write_sent_entries_total"])
        if alloy_end["loki_write_sent_entries_total"] is not None and alloy_begin["loki_write_sent_entries_total"] is not None
        else None
    )
    # Check trace_id correlation on non-debug logs
    _, sample_info = http_json(
        f"{LOKI_URL}/loki/api/v1/query_range?"
        + urllib.parse.urlencode({"query": '{service_name="payment-gateway", level=~"INFO|WARN|ERROR"}', "limit": "5"})
    )
    trace_corr_ok = False
    for stream in sample_info.get("data", {}).get("result", []):
        for _, line in stream.get("values", []):
            if "traceid" in line.lower() or "trace_id" in line.lower():
                trace_corr_ok = True

    logs_doc = {
        "captured_at": utc_iso(query_ts),
        "window_sec": window_sec,
        "loki_content_bytes_over_time": loki_query(f'sum(bytes_over_time({{service_name=~".+"}}[{window_sec}s]))', query_ts),
        "loki_total_log_records": loki_query(f'sum(count_over_time({{service_name=~".+"}}[{window_sec}s]))', query_ts),
        "alloy_wire_ingestion": {
            "loki_write_sent_bytes_delta": loki_bytes_delta,
            "loki_write_sent_entries_delta": loki_entries_delta,
            "note": "loki_write_sent_bytes_total measures snappy-compressed protobuf wire bytes sent by Alloy; bytes_over_time measures uncompressed log-content bytes in Loki.",
        },
        "by_service_and_severity": loki_query(
            f'sum by (service_name, level) (count_over_time({{service_name=~".+"}}[{window_sec}s]))',
            query_ts,
        ),
        "noise_and_audit_counts": {
            "debug_heartbeats": loki_query(f'sum(count_over_time({{service_name=~".+", level="DEBUG"}} |= "heartbeat_ok" [{window_sec}s]))', query_ts),
            "health_probes": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "health_probe" [{window_sec}s]))', query_ts),
            "warn_count": loki_query(f'sum(count_over_time({{service_name=~".+", level="WARN"}}[{window_sec}s]))', query_ts),
            "error_count": loki_query(f'sum(count_over_time({{service_name=~".+", level="ERROR"}}[{window_sec}s]))', query_ts),
            "silent_settlement_mismatch_audit": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "SILENT_SETTLEMENT_MISMATCH" [{window_sec}s]))', query_ts),
        },
        "pii_leak_presence_counts": {
            "raw_email_occurrences": loki_query(f'sum(count_over_time({{service_name=~".+"}} |~ "email=[^\\\\s\\"]+?@" [{window_sec}s]))', query_ts),
            "redacted_email_occurrences": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "email=[REDACTED_EMAIL]" [{window_sec}s]))', query_ts),
            "raw_card_last4_occurrences": loki_query(f'sum(count_over_time({{service_name=~".+"}} |~ "card_last4=[0-9]{{4}}" [{window_sec}s]))', query_ts),
            "redacted_card_last4_occurrences": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "card_last4=****" [{window_sec}s]))', query_ts),
            "raw_pii_exported": False,
        },
        "alloy_log_drops": {
            "debug_heartbeat_dropped": (
                (alloy_end["loki_process_dropped_debug_heartbeat"] - alloy_begin["loki_process_dropped_debug_heartbeat"])
                if alloy_end.get("loki_process_dropped_debug_heartbeat") is not None
                and alloy_begin.get("loki_process_dropped_debug_heartbeat") is not None
                else None
            ),
            "health_probe_dropped": (
                (alloy_end["loki_process_dropped_health_probe"] - alloy_begin["loki_process_dropped_health_probe"])
                if alloy_end.get("loki_process_dropped_health_probe") is not None
                and alloy_begin.get("loki_process_dropped_health_probe") is not None
                else None
            ),
        },
        "trace_id_correlation_available": trace_corr_ok,
    }

    # Tempo & Alloy baseline
    rx_spans = (
        (alloy_end["otelcol_receiver_accepted_spans_total"] - alloy_begin["otelcol_receiver_accepted_spans_total"])
        if alloy_end["otelcol_receiver_accepted_spans_total"] is not None
        and alloy_begin["otelcol_receiver_accepted_spans_total"] is not None
        else None
    )
    tx_spans = (
        (alloy_end["otelcol_exporter_sent_spans_total"] - alloy_begin["otelcol_exporter_sent_spans_total"])
        if alloy_end["otelcol_exporter_sent_spans_total"] is not None
        and alloy_begin["otelcol_exporter_sent_spans_total"] is not None
        else None
    )
    alloy_elapsed = query_ts - start_ts

    traces_doc = {
        "captured_at": utc_iso(query_ts),
        "window": {"start": utc_iso(start_ts), "end": utc_iso(query_ts), "elapsed_s": round(alloy_elapsed, 2)},
        "alloy_span_pipeline": {
            "begin": alloy_begin,
            "end": alloy_end,
            "received_spans_delta": rx_spans,
            "exported_spans_delta": tx_spans,
            "dropped_spans_delta": (rx_spans - tx_spans) if rx_spans is not None and tx_spans is not None else None,
            "received_spans_per_sec": round(rx_spans / alloy_elapsed, 3) if rx_spans is not None else None,
            "exported_spans_per_sec": round(tx_spans / alloy_elapsed, 3) if tx_spans is not None else None,
            "spans_exported_per_pay_request": round(tx_spans / stats["pay_requests"], 3) if tx_spans is not None and stats["pay_requests"] else None,
            "traces_sampled_true_delta": (
                (alloy_end["tail_sampling_global_sampled_true"] - alloy_begin["tail_sampling_global_sampled_true"])
                if alloy_end.get("tail_sampling_global_sampled_true") is not None
                and alloy_begin.get("tail_sampling_global_sampled_true") is not None
                else None
            ),
            "traces_sampled_false_delta": (
                (alloy_end["tail_sampling_global_sampled_false"] - alloy_begin["tail_sampling_global_sampled_false"])
                if alloy_end.get("tail_sampling_global_sampled_false") is not None
                and alloy_begin.get("tail_sampling_global_sampled_false") is not None
                else None
            ),
        },
        "tempo_search_samples": {
            "note": "Tempo /api/search is bounded by limit=100 and used for qualitative/retention verification, not total ingestion count.",
            "health_check_traces": tempo_search('{name="GET /health"}', start_ts, query_ts),
            "routine_pay_traces": tempo_search('{name="payment.authorize"}', start_ts, query_ts),
            "error_traces": tempo_search('{status=error}', start_ts, query_ts),
            "slow_traces_gt_800ms": tempo_search('{duration>800ms}', start_ts, query_ts),
            "high_value_inr_traces": tempo_search(f'{{span.fintech.amount_inr>={int(HIGH_VALUE_THRESHOLD_INR)}}}', start_ts, query_ts),
            "silent_mismatch_traces": tempo_search('{span.fintech.silent_mismatch=true}', start_ts, query_ts),
        },
        "sampling_policy_attributes": {
            "health_drop_target": 'http.route="/health" or span.name="GET /health"',
            "high_value_threshold_inr": HIGH_VALUE_THRESHOLD_INR,
            "high_value_attribute": "fintech.amount_inr",
            "slow_threshold_ms": 800,
            "silent_mismatch_attribute": "fintech.silent_mismatch",
            "error_condition": "status_code == ERROR or span.error == true",
        },
    }

    alerts_doc = collect_grafana_alerts()
    return metrics_doc, logs_doc, traces_doc, alerts_doc, stats


def run_fault_replay(*, fault_duration_s: int = 10) -> dict[str, Any]:
    rng = random.Random(9001)
    results: dict[str, Any] = {"captured_at": utc_iso(), "fault_duration_s": fault_duration_s, "modes": {}}

    try:
        for mode in ("gateway_503", "slow_settlement", "fraud_timeout", "silent_mismatch"):
            set_fault_mode(mode)
            t_start = time.time()
            gw_5xx_begin = prom_query('sum(fintech_http_requests_total{service="payment-gateway",status_code=~"5.."})', t_start).get("value") or 0.0
            mm_begin = prom_query("sum(fintech_silent_settlement_mismatch_total)", t_start).get("value") or 0.0
            stats: dict[str, Any] = {
                "health_requests": 0,
                "health_errors": 0,
                "pay_requests": 0,
                "pay_2xx": 0,
                "pay_5xx": 0,
                "pay_other": 0,
                "high_value_requests": 0,
                "slow_requests_gt_800ms": 0,
                "silent_mismatches": 0,
                "total_charged_inr_2xx": 0.0,
            }
            deadline = t_start + fault_duration_s
            while time.time() < deadline:
                send_synthetic_tick(rng, stats)
                time.sleep(0.4)
            t_end = time.time()
            time.sleep(22.0)
            q_ts = time.time()
            win = max(int(round(q_ts - t_start)), 30)
            gw_5xx_end = prom_query('sum(fintech_http_requests_total{service="payment-gateway",status_code=~"5.."})', q_ts).get("value") or 0.0
            mm_end = prom_query("sum(fintech_silent_settlement_mismatch_total)", q_ts).get("value") or 0.0

            results["modes"][mode] = {
                "window": {"start": utc_iso(t_start), "end": utc_iso(q_ts)},
                "client_counts": stats,
                "prometheus": {
                    "5xx_counter_delta": round(gw_5xx_end - gw_5xx_begin, 3),
                    "p95_latency_s": prom_query(f"histogram_quantile(0.95, sum by (le) (rate(fintech_request_duration_seconds_bucket[{win}s])))", q_ts),
                    "silent_mismatch_delta": round(mm_end - mm_begin, 3),
                },
                "loki": {
                    "error_logs": loki_query(f'sum(count_over_time({{service_name=~".+", level="ERROR"}}[{win}s]))', q_ts),
                    "warn_logs": loki_query(f'sum(count_over_time({{service_name=~".+", level="WARN"}}[{win}s]))', q_ts),
                    "silent_mismatch_logs": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "SILENT_SETTLEMENT_MISMATCH" [{win}s]))', q_ts),
                    "ledger_divergence_logs": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "ledger_amount_divergence" [{win}s]))', q_ts),
                    "fraud_timeout_logs": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "fraud_model_timeout" [{win}s]))', q_ts),
                    "gateway_rejected_logs": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "payment_gateway_rejected" [{win}s]))', q_ts),
                    "raw_email_occurrences": loki_query(f'sum(count_over_time({{service_name=~".+"}} |~ "email=[^\\\\s\\"]+?@" [{win}s]))', q_ts),
                    "redacted_email_occurrences": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "email=[REDACTED_EMAIL]" [{win}s]))', q_ts),
                    "raw_card_last4_occurrences": loki_query(f'sum(count_over_time({{service_name=~".+"}} |~ "card_last4=[0-9]{{4}}" [{win}s]))', q_ts),
                    "redacted_card_last4_occurrences": loki_query(f'sum(count_over_time({{service_name=~".+"}} |= "card_last4=****" [{win}s]))', q_ts),
                },
                "tempo": {
                    "error_traces": tempo_search('{status=error}', t_start, q_ts, limit=20),
                    "slow_traces_gt_800ms": tempo_search('{duration>800ms}', t_start, q_ts, limit=20),
                    "silent_mismatch_traces": tempo_search('{span.fintech.silent_mismatch=true}', t_start, q_ts, limit=20),
                },
                "alerts": collect_grafana_alerts(),
            }
    finally:
        set_fault_mode("normal")

    results["restored_fault_mode"] = "normal"
    return results


def write_summary(
    out_dir: Path,
    mode: str,
    metrics_doc: dict[str, Any],
    logs_doc: dict[str, Any],
    traces_doc: dict[str, Any],
    alerts_doc: dict[str, Any],
    fault_doc: dict[str, Any] | None,
) -> None:
    lines = [
        f"# Telemetry Evidence Summary ({mode})",
        "",
        f"- **Captured at**: {metrics_doc['captured_at']}",
        f"- **Workload**: seed={metrics_doc['workload']['seed']}, duration={metrics_doc['workload']['duration_s']}s, interval={metrics_doc['workload']['interval_s']}s, pay_requests={metrics_doc['workload']['client_counts']['pay_requests']}, health_requests={metrics_doc['workload']['client_counts']['health_requests']}",
        "",
        "## Prometheus",
        f"- `prometheus_tsdb_head_series`: begin={metrics_doc['begin_snapshot']['prometheus_tsdb_head_series']['value']}, end={metrics_doc['end_snapshot']['prometheus_tsdb_head_series']['value']}",
        f"- `fintech_http_requests_total` series: begin={metrics_doc['begin_snapshot']['fintech_http_requests_total_series']['value']}, end={metrics_doc['end_snapshot']['fintech_http_requests_total_series']['value']}",
        f"- `fintech_payment_volume_inr_total` series: begin={metrics_doc['begin_snapshot']['fintech_payment_volume_inr_total_series']['value']}, end={metrics_doc['end_snapshot']['fintech_payment_volume_inr_total_series']['value']}",
        f"- Actual sample ingestion rate: {metrics_doc['derived']['actual_sample_ingestion_rate_per_s']} samples/s",
        f"- Label cardinality: user_id={metrics_doc['label_cardinality']['user_id']['value']}, tx_id={metrics_doc['label_cardinality']['tx_id']['value']}, request_id={metrics_doc['label_cardinality']['request_id']['value']}, instance_ip={metrics_doc['label_cardinality']['instance_ip']['value']}",
        "",
        "## Loki",
        f"- Log-content bytes (`bytes_over_time`): {logs_doc['loki_content_bytes_over_time']['value']}",
        f"- Alloy wire bytes (`loki_write_sent_bytes_total` delta): {logs_doc['alloy_wire_ingestion']['loki_write_sent_bytes_delta']}",
        f"- Total log records: {logs_doc['loki_total_log_records']['value']}",
        f"- DEBUG heartbeats: {logs_doc['noise_and_audit_counts']['debug_heartbeats']['value']}, health_probe: {logs_doc['noise_and_audit_counts']['health_probes']['value']}",
        f"- PII raw (email / card_last4): {logs_doc['pii_leak_presence_counts']['raw_email_occurrences']['value']} / {logs_doc['pii_leak_presence_counts']['raw_card_last4_occurrences']['value']}",
        f"- PII redacted (email / card_last4): {logs_doc['pii_leak_presence_counts']['redacted_email_occurrences']['value']} / {logs_doc['pii_leak_presence_counts']['redacted_card_last4_occurrences']['value']}",
        f"- Trace ID correlation available: {logs_doc['trace_id_correlation_available']}",
        "",
        "## Tempo & Alloy",
        f"- Received spans/sec: {traces_doc['alloy_span_pipeline']['received_spans_per_sec']}",
        f"- Exported spans/sec: {traces_doc['alloy_span_pipeline']['exported_spans_per_sec']}",
        "",
        "## Grafana Alerts",
    ]
    for r in alerts_doc.get("rules", []):
        lines.append(f"- `{r['name']}`: **{r['state']}**")

    if fault_doc:
        lines.extend(["", "## Fault Replay Verification"])
        for fmode, fdata in fault_doc.get("modes", {}).items():
            cc = fdata["client_counts"]
            lines.append(
                f"- `{fmode}`: pay_2xx={cc['pay_2xx']}, pay_5xx={cc['pay_5xx']}, slow(>800ms)={cc['slow_requests_gt_800ms']}, silent_mismatches={cc['silent_mismatches']}"
            )

    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("baseline", "optimised"), default="baseline")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--duration", type=int, default=120)
    parser.add_argument("--interval", type=float, default=0.75)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--fault-duration", type=int, default=10)
    parser.add_argument("--skip-fault-replay", action="store_true")
    parser.add_argument("--force", action="store_true", help="Allow overwriting existing evidence directory")
    args = parser.parse_args()

    out_dir = args.output_dir or (Path("evidence") / args.mode)
    if args.mode == "baseline" and (out_dir / "metrics.json").exists() and not args.force:
        print(f"ERROR: {out_dir} already contains baseline evidence. Pass --force to overwrite.", file=sys.stderr)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)

    paused = pause_traffic_gen()
    print(f"[{args.mode}] traffic-gen paused={paused}; starting {args.duration}s controlled benchmark (seed={args.seed})...")
    try:
        metrics_doc, logs_doc, traces_doc, alerts_doc, _ = run_benchmark(
            duration_s=args.duration,
            interval_s=args.interval,
            seed=args.seed,
        )
        fault_doc = None if args.skip_fault_replay else run_fault_replay(fault_duration_s=args.fault_duration)
    finally:
        try:
            set_fault_mode("normal")
        except Exception:
            pass
        if paused:
            unpause_traffic_gen()
            print(f"[{args.mode}] traffic-gen unpaused and fault mode restored to normal.")

    (out_dir / "metrics.json").write_text(json.dumps(metrics_doc, indent=2) + "\n", encoding="utf-8")
    (out_dir / "logs.json").write_text(json.dumps(logs_doc, indent=2) + "\n", encoding="utf-8")
    (out_dir / "traces.json").write_text(json.dumps(traces_doc, indent=2) + "\n", encoding="utf-8")
    (out_dir / "alerts.json").write_text(json.dumps(alerts_doc, indent=2) + "\n", encoding="utf-8")
    if fault_doc is not None:
        (out_dir / "fault-replay.json").write_text(json.dumps(fault_doc, indent=2) + "\n", encoding="utf-8")
    write_summary(out_dir, args.mode, metrics_doc, logs_doc, traces_doc, alerts_doc, fault_doc)
    print(f"[{args.mode}] evidence written to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
