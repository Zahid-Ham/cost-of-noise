#!/usr/bin/env python3
"""Focused Grafana Unified Alerting validation for Phase 06."""

from __future__ import annotations

import base64
import json
import random
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GATEWAY_URL = "http://localhost:8011"
GRAFANA_URL = "http://localhost:3000"
LOKI_URL = "http://localhost:3100"
TEMPO_URL = "http://localhost:3200"
AUTH = ("admin", "admin")


def utc_iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc).isoformat()


def http_json(url: str, *, method: str = "GET", payload: dict[str, Any] | None = None, auth: tuple[str, str] | None = None) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if auth is not None:
        tok = base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
        headers["Authorization"] = f"Basic {tok}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            raw = r.read().decode("utf-8")
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        return exc.code, {}


def get_rules_state() -> dict[str, dict[str, Any]]:
    st, data = http_json(f"{GRAFANA_URL}/api/prometheus/grafana/api/v1/rules", auth=AUTH)
    out: dict[str, dict[str, Any]] = {}
    if st == 200 and data.get("status") == "success":
        for g in data.get("data", {}).get("groups", []):
            for r in g.get("rules", []):
                out[r["name"]] = {"state": r["state"], "health": r["health"], "group": g["name"]}
    return out


def set_fault(mode: str) -> None:
    st, _ = http_json(f"{GATEWAY_URL}/admin/fault", method="POST", payload={"mode": mode})
    if st != 200:
        raise RuntimeError(f"set_fault({mode}) failed: {st}")


def send_pay(rng: random.Random, high_value: bool = False) -> tuple[int, dict[str, Any]]:
    uid = rng.randint(1, 500)
    amt = round(rng.uniform(6000.0, 20000.0), 2) if high_value else round(rng.uniform(100.0, 800.0), 2)
    payload = {
        "user_id": f"usr_{uid:05d}",
        "amount_inr": amt,
        "corridor": rng.choice(("upi_collect", "upi_qr", "imps", "card_3ds")),
        "merchant_tier": rng.choice(("retail", "enterprise", "smb")),
        "customer_email": f"customer.{uid}@example.in",
        "card_last4": "4242",
    }
    return http_json(f"{GATEWAY_URL}/pay", method="POST", payload=payload)


def wait_for_alert(target_alerts: list[str], *, drive_fn, timeout_s: float = 45.0) -> dict[str, Any]:
    t0 = time.time()
    transitions: dict[str, list[dict[str, Any]]] = {a: [] for a in target_alerts}
    last_states: dict[str, str] = {}
    fired_at: dict[str, float] = {}

    while time.time() - t0 < timeout_s:
        drive_fn()
        states = get_rules_state()
        now = time.time()
        for a in target_alerts:
            st = states.get(a, {}).get("state", "unknown")
            if st != last_states.get(a):
                transitions[a].append({"state": st, "at": utc_iso(now), "elapsed_s": round(now - t0, 2)})
                last_states[a] = st
                if st == "firing" and a not in fired_at:
                    fired_at[a] = now
        if all(a in fired_at for a in target_alerts):
            break
        time.sleep(2.0)

    return {
        "started_at": utc_iso(t0),
        "transitions": transitions,
        "detection_latency_s": {a: round(fired_at[a] - t0, 2) if a in fired_at else None for a in target_alerts},
        "all_fired": all(a in fired_at for a in target_alerts),
    }


def wait_for_recovery(alerts: list[str], timeout_s: float = 110.0) -> dict[str, Any]:
    t0 = time.time()
    recovered_at: dict[str, float] = {}
    while time.time() - t0 < timeout_s:
        states = get_rules_state()
        now = time.time()
        for a in alerts:
            if states.get(a, {}).get("state") == "inactive" and a not in recovered_at:
                recovered_at[a] = now
        if len(recovered_at) == len(alerts):
            break
        time.sleep(5.0)
    return {
        "recovery_started_at": utc_iso(t0),
        "recovered_at": {a: utc_iso(recovered_at[a]) if a in recovered_at else None for a in alerts},
        "recovery_latency_s": {a: round(recovered_at[a] - t0, 2) if a in recovered_at else None for a in alerts},
        "all_recovered": len(recovered_at) == len(alerts),
    }


def main() -> int:
    out_dir = Path("evidence/phase06-alerting")
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile("evidence/baseline/alerts.json", out_dir / "baseline-alerts.json")

    rng = random.Random(2026)
    normal_states = get_rules_state()
    (out_dir / "optimised-alerts.json").write_text(json.dumps({
        "captured_at": utc_iso(),
        "rules": normal_states,
        "false_positives_on_normal": [k for k, v in normal_states.items() if v["state"] != "inactive"],
    }, indent=2) + "\n")

    scenarios: dict[str, Any] = {}
    try:
        # 1. gateway_503 + high_value_failure
        set_fault("gateway_503")
        print("[phase06] Testing gateway_503 + high-value failure...")
        scenarios["gateway_503_and_high_value"] = wait_for_alert(
            ["Payment Gateway Availability — Critical", "High-Value Payment Failure — Critical"],
            drive_fn=lambda: [send_pay(rng, high_value=True) for _ in range(3)],
            timeout_s=50.0,
        )
        set_fault("normal")

        # 2. slow_settlement
        set_fault("slow_settlement")
        print("[phase06] Testing slow_settlement...")
        scenarios["slow_settlement"] = wait_for_alert(
            ["Settlement Latency Degradation — Warning"],
            drive_fn=lambda: send_pay(rng, high_value=False),
            timeout_s=50.0,
        )
        set_fault("normal")

        # 3. fraud_timeout
        set_fault("fraud_timeout")
        print("[phase06] Testing fraud_timeout...")
        scenarios["fraud_timeout"] = wait_for_alert(
            ["Fraud Service Degradation — Warning"],
            drive_fn=lambda: [send_pay(rng, high_value=False) for _ in range(2)],
            timeout_s=50.0,
        )
        set_fault("normal")

        # 4. silent_mismatch
        set_fault("silent_mismatch")
        print("[phase06] Testing silent_mismatch...")
        scenarios["silent_mismatch"] = wait_for_alert(
            ["Silent Settlement Mismatch — Critical"],
            drive_fn=lambda: [send_pay(rng, high_value=False) for _ in range(2)],
            timeout_s=45.0,
        )
        set_fault("normal")

        # 5. telemetry_pipeline_failure (pause alloy safely)
        print("[phase06] Testing telemetry_pipeline_failure (pausing alloy)...")
        subprocess.run(["docker", "pause", "alloy"], check=True, capture_output=True)
        try:
            scenarios["telemetry_pipeline_failure"] = wait_for_alert(
                ["Telemetry Pipeline Failure — Critical"],
                drive_fn=lambda: None,
                timeout_s=50.0,
            )
        finally:
            subprocess.run(["docker", "unpause", "alloy"], check=True, capture_output=True)
            print("[phase06] Alloy unpaused.")

        print("[phase06] Waiting for all 6 alerts to recover to inactive (Normal)...")
        recovery = wait_for_recovery(list(normal_states.keys()), timeout_s=120.0)
    finally:
        set_fault("normal")
        subprocess.run(["docker", "unpause", "alloy"], capture_output=True)

    # Correlated Loki + Tempo evidence check
    _, loki_sm = http_json(f"{LOKI_URL}/loki/api/v1/query?" + urllib.parse.urlencode({"query": 'sum(count_over_time({service_name="payment-gateway"} |= "SILENT_SETTLEMENT_MISMATCH" [5m]))'}))
    _, tempo_sm = http_json(f"{TEMPO_URL}/api/search?" + urllib.parse.urlencode({"q": "{span.fintech.silent_mismatch=true}", "limit": "5"}))

    validation = {
        "captured_at": utc_iso(),
        "scenarios": scenarios,
        "recovery": recovery,
        "correlation_evidence": {
            "loki_silent_mismatch_5m": loki_sm.get("data", {}).get("result", []),
            "tempo_silent_mismatch_trace_ids": [t.get("traceID") for t in tempo_sm.get("traces", [])],
        },
    }
    (out_dir / "alert-validation.json").write_text(json.dumps(validation, indent=2) + "\n")
    (out_dir / "fault-replay.json").write_text(json.dumps(scenarios, indent=2) + "\n")

    base_alerts = json.loads((out_dir / "baseline-alerts.json").read_text())
    comparison = {
        "baseline_rules_count": len(base_alerts.get("rules", [])),
        "baseline_firing_on_normal": sum(1 for r in base_alerts.get("rules", []) if r.get("state") == "firing"),
        "optimised_rules_count": len(normal_states),
        "optimised_firing_on_normal": sum(1 for v in normal_states.values() if v["state"] != "inactive"),
        "removed_legacy_rules": [r["name"] for r in base_alerts.get("rules", [])],
        "all_6_fault_scenarios_fired": all(s.get("all_fired") for s in scenarios.values()),
        "all_6_alerts_recovered": recovery.get("all_recovered"),
    }
    (out_dir / "comparison.json").write_text(json.dumps(comparison, indent=2) + "\n")

    lines = [
        "# Phase 06 Alerting Validation Summary",
        "",
        f"- **Baseline rules**: {comparison['baseline_rules_count']} ({comparison['baseline_firing_on_normal']} firing on healthy traffic)",
        f"- **Optimised rules**: {comparison['optimised_rules_count']} ({comparison['optimised_firing_on_normal']} firing on healthy traffic)",
        "",
        "## Fault Detection Latencies & Recovery",
    ]
    for sc_name, sc_data in scenarios.items():
        lines.append(f"- `{sc_name}`: all_fired={sc_data['all_fired']}, latencies={sc_data['detection_latency_s']}")
    lines.append(f"- **All 6 recovered to Normal**: {recovery['all_recovered']} (`{recovery['recovery_latency_s']}`)")
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n")

    print("[phase06] Done:", json.dumps(comparison, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
