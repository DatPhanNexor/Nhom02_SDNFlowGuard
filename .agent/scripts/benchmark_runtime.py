"""Measure real runtime API latency, ONOS polling, ES lag, SQLite latency, and Docker stats."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import sqlite3
import statistics
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[2]
API = os.environ.get("SDNFLOW_API_URL", "http://127.0.0.1:5000")
ONOS = os.environ.get("SDNFLOW_ONOS_URL", "http://127.0.0.1:8181/onos/v1")
ES = os.environ.get("SDNFLOW_ELK_URL", "http://127.0.0.1:9200")
DB = Path(os.environ.get("SDNFLOW_DB_PATH", str(ROOT / "database" / "sdnflowguard.db")))


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


def measure_http(url, n=25, warmup=3, auth=None):
    session = requests.Session()
    for _ in range(warmup):
        try:
            session.get(url, auth=auth, timeout=5)
        except Exception:
            pass
    lat = []
    ok = 0
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            r = session.get(url, auth=auth, timeout=5)
            if r.status_code == 200:
                ok += 1
        except Exception:
            pass
        lat.append((time.perf_counter() - t0) * 1000.0)
    session.close()
    err_rate = round(((n - ok) / max(n, 1)) * 100.0, 2)
    return {"ok": ok, "n": n, "error_rate_pct": err_rate, "p50_ms": pct(lat, 50), "p95_ms": pct(lat, 95), "p99_ms": pct(lat, 99)}


def measure_concurrent_reads(urls, workers=4, requests_per_worker=25):
    lat = []
    ok = 0
    total = workers * requests_per_worker

    def worker(idx):
        local_lat = []
        local_ok = 0
        s = requests.Session()
        for j in range(requests_per_worker):
            target = urls[(idx + j) % len(urls)]
            t0 = time.perf_counter()
            try:
                r = s.get(target, timeout=5)
                if r.status_code == 200:
                    local_ok += 1
            except Exception:
                pass
            local_lat.append((time.perf_counter() - t0) * 1000.0)
        s.close()
        return local_ok, local_lat

    t_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for w_ok, w_lat in ex.map(worker, range(workers)):
            ok += w_ok
            lat.extend(w_lat)
    elapsed_s = max(time.perf_counter() - t_start, 0.001)
    return {
        "workers": workers,
        "total_requests": total,
        "ok": ok,
        "error_rate_pct": round(((total - ok) / max(total, 1)) * 100.0, 2),
        "throughput_rps": round(ok / elapsed_s, 2),
        "p50_ms": pct(lat, 50),
        "p95_ms": pct(lat, 95),
        "p99_ms": pct(lat, 99),
    }


def measure_es_lag():
    try:
        r = requests.post(
            f"{ES}/sdnflowguard-events-*/_search",
            json={"size": 20, "sort": [{"@timestamp": {"order": "desc"}}], "query": {"term": {"event_type.keyword": "sdn_port_traffic"}}},
            timeout=5,
        )
        r.raise_for_status()
        hits = r.json().get("hits", {}).get("hits", [])
        if not hits:
            return {"status": "NO_DATA"}
        lags = []
        freshness = []
        now = datetime.now(timezone.utc)
        for h in hits:
            src = h.get("_source", {})
            ts = src.get("@timestamp")
            obs = src.get("observed_at_utc")
            if ts:
                clean_ts = re.sub(r"(\.\d{6})\d+", r"\1", str(ts).replace("Z", "+00:00"))
                dt_ts = datetime.fromisoformat(clean_ts)
                freshness.append((now - dt_ts).total_seconds())
                if obs:
                    clean_obs = re.sub(r"(\.\d{6})\d+", r"\1", str(obs).replace("Z", "+00:00"))
                    dt_obs = datetime.fromisoformat(clean_obs)
                    lags.append(max(0.0, (dt_ts - dt_obs).total_seconds()))
        return {
            "status": "HEALTHY",
            "latest_freshness_s": round(min(freshness), 3) if freshness else None,
            "p95_freshness_s": pct(freshness, 95),
            "p50_ingestion_lag_s": pct(lags, 50),
            "p95_ingestion_lag_s": pct(lags, 95),
        }
    except Exception as exc:
        return {"status": "OFFLINE", "error": str(exc)}


def measure_sqlite():
    if not DB.is_file():
        return {"status": "MISSING"}
    lat = []
    lock_errors = 0
    for _ in range(20):
        t0 = time.perf_counter()
        try:
            con = sqlite3.connect(str(DB), timeout=15)
            con.execute("SELECT COUNT(*) FROM flows").fetchone()
            con.execute("SELECT * FROM flows ORDER BY last_seen_utc DESC LIMIT 50").fetchall()
            con.close()
        except sqlite3.OperationalError:
            lock_errors += 1
        except Exception:
            try:
                con = sqlite3.connect(str(DB), timeout=15)
                con.execute("SELECT * FROM flows LIMIT 50").fetchall()
                con.close()
            except Exception:
                lock_errors += 1
        lat.append((time.perf_counter() - t0) * 1000.0)
    con = sqlite3.connect(str(DB), timeout=15)
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    journal = con.execute("PRAGMA journal_mode").fetchone()[0]
    con.close()
    return {
        "p50_ms": pct(lat, 50),
        "p95_ms": pct(lat, 95),
        "p99_ms": pct(lat, 99),
        "lock_errors": lock_errors,
        "integrity": integrity,
        "journal_mode": journal,
        "size_bytes": DB.stat().st_size,
    }


def docker_stats():
    try:
        out = subprocess.check_output(
            ["docker", "stats", "--no-stream", "--format", "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}"],
            text=True,
            timeout=15,
        )
        rows = []
        for line in out.strip().splitlines():
            parts = line.split("|")
            if len(parts) == 3 and "sdnflowguard" in parts[0]:
                rows.append({"container": parts[0], "cpu": parts[1], "mem": parts[2]})
        return rows
    except Exception as exc:
        return [{"error": str(exc)}]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=25, help="Post-warmup samples per endpoint (5 APIs x 25 = 125)")
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--concurrent-workers", type=int, default=4)
    parser.add_argument("--concurrent-per-worker", type=int, default=25)
    args = parser.parse_args()

    api_urls = [
        f"{API}/api/health",
        f"{API}/api/get-flows?page=1&page_size=25",
        f"{API}/api/live-flows",
        f"{API}/api/topology",
        f"{API}/api/get-anomalies",
    ]
    report = {
        "measured_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "workload": {
            "warmup_per_endpoint": args.warmup,
            "samples_per_endpoint": args.samples,
            "total_sequential_api_samples": args.samples * 5,
            "concurrent_workers": args.concurrent_workers,
            "concurrent_total_requests": args.concurrent_workers * args.concurrent_per_worker,
        },
        "api_health": measure_http(api_urls[0], args.samples, args.warmup),
        "api_get_flows": measure_http(api_urls[1], args.samples, args.warmup),
        "api_live_flows": measure_http(api_urls[2], args.samples, args.warmup),
        "api_topology": measure_http(api_urls[3], args.samples, args.warmup),
        "api_get_anomalies": measure_http(api_urls[4], args.samples, args.warmup),
        "concurrent_reads": measure_concurrent_reads(api_urls, args.concurrent_workers, args.concurrent_per_worker),
        "onos_flows_poll": measure_http(f"{ONOS}/flows", args.samples, args.warmup, auth=("onos", "rocks")),
        "elasticsearch_lag": measure_es_lag(),
        "sqlite": measure_sqlite(),
        "docker_stats": docker_stats(),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
