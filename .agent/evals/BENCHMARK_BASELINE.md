# Performance, Freshness & Detection Benchmark Baseline

Measured against the live 6-container SDNFlowGuard stack + Mininet/OVS reference topology (6 switches, 9 hosts, 10 directed links) on `2026-12-14T11:00:37Z` via `.agent/scripts/benchmark_runtime.py --samples 25 --warmup 3 --concurrent-workers 4 --concurrent-per-worker 25`.

## 1. Sequential API & Controller Latency (Post-Warmup: 3 warmup + 25 samples/endpoint = 125 API samples)
| Endpoint / Operation | Samples | Error Rate | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|---:|---:|
| `GET /api/health` | 25/25 | 0.0% | 7.05 | 10.43 | 10.78 |
| `GET /api/get-flows?page=1&page_size=25` (SQLite WAL) | 25/25 | 0.0% | 43.05 | 59.09 | 69.32 |
| `GET /api/live-flows` (ONOS REST proxy) | 25/25 | 0.0% | 10.97 | 14.47 | 16.96 |
| `GET /api/topology` (ONOS devices/hosts/links) | 25/25 | 0.0% | 118.07 | 172.49 | 178.11 |
| `GET /api/get-anomalies` (SQLite WAL) | 25/25 | 0.0% | 30.13 | 35.27 | 38.53 |
| Direct ONOS `GET /onos/v1/flows` | 25/25 | 0.0% | 6.29 | 7.68 | 8.00 |

## 2. Concurrent-Read Workload (4 threads × 25 requests = 100 mixed API reads)
- **Requests:** `100/100` HTTP 200 (`0.0%` error rate)
- **Throughput:** `83.71 req/s`
- **Latency:** p50 `37.68 ms`, p95 `132.07 ms`, p99 `138.13 ms`

## 3. Measured Telemetry-to-UI Freshness & SQLite Performance
| Metric | Measured Value | Measurement Method |
|---|---|---|
| Live SDN Network & Port Throughput UI Freshness | `0.71 s` behind browser `Date.now()` | Live Chrome DevTools measurement (`17:54:20 UTC+7`, 5s UI poll) |
| Dashboard Header / Alerts / ELK Card Refresh | `8.71 s – 10.71 s` behind `Date.now()` | Live Chrome DevTools measurement (30s chart poll) |
| ELK Latest Sample Freshness (Backend API & ES) | `1.48 s – 4.35 s` (`p95 = 4.30 s`) | Live browser network inspect & `benchmark_runtime.py` |
| SQLite Query Latency (20 runs, WAL mode) | p50 `1.35 ms` / p95 `2.11 ms` / p99 `2.26 ms` | Direct SQLite benchmark (`0` lock errors, `integrity=ok`, `151,552 B`) |

## 4. Labeled Anomaly Detection Validation (6 Deterministic Scenarios, 5s sample interval)
- **Scenarios:** Benign baseline, single transient spike, 2 sustained high-rate bursts (`>=15 PPS` for 2 consecutive samples), cooldown flapping oscillation, duplicate/out-of-order samples.
- **Results:** `TP = 2`, `FP = 0`, `FN = 0`, `TN = 4`; **Measured Detection Latency = `5 s`** (1 sample interval after initial anomalous sample for 2-consecutive-sample rule).
- *Note:* Zero false positives observed on the 6 controlled validation scenarios; this does not represent a generalized production false-positive rate across unseen traffic distributions.

## 5. Container Resource Usage (`docker stats --no-stream`)
| Container | CPU % | Memory Usage / Limit |
|---|---:|---|
| `sdnflowguard-backend` | 4.20% | `76.03 MiB / 160 MiB` |
| `sdnflowguard-frontend` | 0.00% | `15.39 MiB / 96 MiB` |
| `sdnflowguard-onos` | 2.60% | `896.2 MiB / 1.367 GiB` |
| `sdnflowguard-logstash` | 4.10% | `664 MiB / 960 MiB` |
| `sdnflowguard-elasticsearch` | 7.19% | `1.113 GiB / 1.406 GiB` |
| `sdnflowguard-kibana` | 6.98% | `620.2 MiB / 800 MiB` |

## 6. OpenFlow 1.3 Meter Steady-State Accuracy (`500 kbps` Target, `±10%` Tolerance)
Measured on `2026-12-14T11:15:00Z` between Mininet `h3 (10.0.0.3)` and `h1 (10.0.0.1)` across OVS `s1` (`of:0000000000000001`), using `1000 B` UDP payload (`1042 B` L2 Ethernet frames) at ~350 pps:

| Measurement Window | Duration (s) | Forwarded Pkts | UDP Payload Rate (kbps) | L2 Wire Rate (kbps) | Error vs 500 kbps Target |
|---|---:|---:|---:|---:|---:|
| Baseline (no meter) | 4.997 | 1,750 | 2,801.45 | 2,919.12 | N/A |
| Meter `500 kbps` — Warm-up (`0–2.5s`) | 2.500 | 269 | 668.80 | 696.89 | +39.38% (initial OVS 1s bucket drain) |
| Meter `500 kbps` — **Steady State (`2.5–10.5s`)** | **7.986** | **480** | **480.86** | **501.06** | **+0.21% PASS (`±10%` tolerance)** |
| Post-Cleanup Recovery | 3.997 | 1,400 | 2,802.04 | 2,919.73 | N/A (100% restored) |

- **Independent OVS Switch Counter (`ovs-ofctl -O OpenFlow13 meter-stats s1`):** `meter:1 flow_count:1 packet_in_count:4025 byte_in_count:4194050`, `band 0` dropped `3,276` packets (`3,413,592` bytes), leaving `749` forwarded packets (exact match with `h1` receiver `total_pkts=749`).
