import argparse
import base64
from collections import deque
import json
import os
from pathlib import Path
import sys
import time
import uuid

from datetime import datetime, timezone
from urllib.request import Request, urlopen

if os.name == "nt":
    import msvcrt
else:
    import fcntl

COLLECTOR_STATE_DIR = Path(__file__).resolve().parent / "state"
COLLECTOR_LOCK_PATH = COLLECTOR_STATE_DIR / "onos_port_collector.lock"
MAX_BUFFERED_EVENTS = 200

COLLECTOR_STATUS = {
    "state": "INITIALIZING",
    "running": False,
    "cycles": 0,
    "events_sent_total": 0,
    "dropped_events_total": 0,
    "buffered_events": 0,
    "buffer_capacity": MAX_BUFFERED_EVENTS,
    "buffer_utilization_pct": 0.0,
    "consecutive_errors": 0,
    "last_cycle_utc": None,
    "last_error": None,
}


def get_collector_status():
    """Return a snapshot of port collector health, queue utilization, and dropped-event metrics."""
    return dict(COLLECTOR_STATUS)


def enqueue_buffered_event(pending_buffer, event, status=None):
    """Push event into bounded retry queue, explicitly accounting for overflow drops."""
    target_status = COLLECTOR_STATUS if status is None else status
    cap = pending_buffer.maxlen or MAX_BUFFERED_EVENTS
    dropped = False
    if len(pending_buffer) >= cap:
        target_status["dropped_events_total"] = int(target_status.get("dropped_events_total", 0)) + 1
        dropped = True
        print(
            "[OVERFLOW_DROP] dropped_events_total={} buffered={}/{} utilization=100.0%".format(
                target_status["dropped_events_total"], cap, cap
            ),
            flush=True,
        )
    pending_buffer.append(event)
    target_status["buffered_events"] = len(pending_buffer)
    target_status["buffer_capacity"] = cap
    target_status["buffer_utilization_pct"] = round((len(pending_buffer) / max(cap, 1)) * 100.0, 2)
    if dropped or target_status.get("dropped_events_total", 0) > 0:
        target_status["state"] = "DEGRADED"
    elif len(pending_buffer) > 0:
        target_status["state"] = "BACKPRESSURE"
    return dropped


ONOS_BASE_URL = (
    os.environ.get("SDNFLOW_ONOS_URL")
    or "http://127.0.0.1:8181/onos/v1"
).rstrip("/")
ONOS_URL = ONOS_BASE_URL + "/statistics/ports"
ONOS_HOSTS_URL = ONOS_BASE_URL + "/hosts"
LOGSTASH_URL = os.environ.get("SDNFLOW_LOGSTASH_URL") or "http://{}:{}/".format(
    os.environ.get("SDNFLOW_LOGSTASH_HOST") or "127.0.0.1",
    os.environ.get("SDNFLOW_LOGSTASH_PORT") or "18080",
)

COUNTERS = (
    "bytesReceived",
    "bytesSent",
    "packetsReceived",
    "packetsSent",
)


def read_statistics(auth):
    request = Request(
        ONOS_URL,
        headers={
            "Authorization": auth,
            "Accept": "application/json",
        },
        method="GET",
    )

    with urlopen(request, timeout=10) as response:
        data = json.load(response)

    result = {}

    for device in data.get("statistics", []):
        device_id = device.get("device")

        if not device_id:
            continue

        for port in device.get("ports", []):
            port_id = str(port.get("port", ""))

            if not port_id.isdecimal():
                continue

            # Skip reserved OpenFlow ports.
            if int(port_id) >= 0xFFFFFF00:
                continue

            try:
                counters = {
                    name: int(port[name])
                    for name in COUNTERS
                }
            except (KeyError, TypeError, ValueError):
                continue

            if any(value < 0 for value in counters.values()):
                continue

            result[(device_id, port_id)] = counters

    return result


def read_host_attachments(auth):
    """Fetch ONOS host attachments keyed by (device_id, port_number)."""
    attachments = {}
    try:
        request = Request(
            ONOS_HOSTS_URL,
            headers={
                "Authorization": auth,
                "Accept": "application/json",
            },
            method="GET",
        )
        with urlopen(request, timeout=5) as response:
            data = json.load(response)
        for host in data.get("hosts", []):
            ips = [str(ip).strip() for ip in (host.get("ipAddresses") or []) if ip]
            mac = host.get("mac")
            for loc in host.get("locations", []):
                elem = loc.get("elementId")
                port = str(loc.get("port", "")).strip()
                if not elem or not port:
                    continue
                bucket = attachments.setdefault((elem, port), {"ips": [], "macs": []})
                for ip in ips:
                    if ip not in bucket["ips"]:
                        bucket["ips"].append(ip)
                if mac and mac not in bucket["macs"]:
                    bucket["macs"].append(mac)
    except Exception:
        return {}
    return attachments


def send_event(event):
    body = json.dumps(event).encode("utf-8")

    request = Request(
        LOGSTASH_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urlopen(request, timeout=10) as response:
        if response.status not in (200, 201, 202, 204):
            raise RuntimeError(
                "Logstash rejected the event"
            )


def _acquire_collector_lock():
    """Ensure only one ONOS port telemetry collector instance runs concurrently."""
    COLLECTOR_STATE_DIR.mkdir(parents=True, exist_ok=True)
    handle = open(COLLECTOR_LOCK_PATH, "a+b")
    handle.seek(0, os.SEEK_END)
    if handle.tell() == 0:
        handle.write(b"0")
        handle.flush()
    handle.seek(0)
    try:
        if os.name == "nt":
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def _release_collector_lock(handle):
    if handle is None:
        return
    try:
        handle.seek(0)
        if os.name == "nt":
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    finally:
        handle.close()


def run_collector(interval=15, count=3):
    if interval < 5 or count < 0 or count == 1:
        raise ValueError("interval >= 5 and count must be 0 or >= 2")
    user = os.environ.get("SDNFLOW_ONOS_USER")
    password = os.environ.get("SDNFLOW_ONOS_PASSWORD")

    if not user or not password:
        raise SystemExit("ONOS credentials missing")

    lock_handle = _acquire_collector_lock()
    if lock_handle is None:
        print("[SKIP] Another ONOS port telemetry collector instance is already running.", flush=True)
        return

    encoded = base64.b64encode(
        f"{user}:{password}".encode("utf-8")
    ).decode("ascii")

    auth = "Basic " + encoded

    previous = None
    previous_time = None
    sent = 0
    consecutive_errors = 0
    pending_buffer = deque(maxlen=MAX_BUFFERED_EVENTS)
    COLLECTOR_STATUS.update({
        "state": "ACTIVE",
        "running": True,
        "buffer_capacity": MAX_BUFFERED_EVENTS,
        "buffered_events": 0,
        "buffer_utilization_pct": 0.0,
        "last_error": None,
    })

    print("SDNFlowGuard Port Traffic Collector")
    print("Interval:", interval, "seconds", flush=True)

    cycle = 0
    try:
        while count == 0 or cycle < count:
            cycle += 1
            sleep_seconds = interval
            try:
                while pending_buffer:
                    send_event(pending_buffer[0])
                    pending_buffer.popleft()
                    sent += 1
                    COLLECTOR_STATUS["events_sent_total"] = sent
                    COLLECTOR_STATUS["buffered_events"] = len(pending_buffer)
                    COLLECTOR_STATUS["buffer_utilization_pct"] = round(
                        (len(pending_buffer) / MAX_BUFFERED_EVENTS) * 100.0, 2
                    )

                current = read_statistics(auth)
                now = time.monotonic()

                if not current:
                    raise RuntimeError(
                        "ONOS returned no valid port counters"
                    )

                if previous is None:
                    print(
                        "[BASELINE] Cycle={} Ports={}".format(
                            cycle, len(current)
                        ),
                        flush=True,
                    )

                else:
                    seconds = now - previous_time
                    host_attachments = read_host_attachments(auth)
                    cycle_events = 0

                    for key, counters in current.items():
                        old = previous.get(key)

                        if old is None:
                            continue

                        if any(
                            counters[name] < old[name]
                            for name in COUNTERS
                        ):
                            print(
                                "[RESET] Device={} Port={}".format(
                                    key[0], key[1]
                                )
                            )
                            continue

                        rx_delta = (
                            counters["bytesReceived"]
                            - old["bytesReceived"]
                        )
                        tx_delta = (
                            counters["bytesSent"]
                            - old["bytesSent"]
                        )

                        rx_packets_delta = (
                            counters["packetsReceived"]
                            - old["packetsReceived"]
                        )
                        tx_packets_delta = (
                            counters["packetsSent"]
                            - old["packetsSent"]
                        )

                        event = {
                            "event_id": uuid.uuid4().hex,
                            "event_type": "sdn_port_traffic",
                            "project": "SDNFlowGuard",
                            "source": "ONOS",
                            "collection_method": "ONOS_REST_API",
                            "test_only": False,
                            "severity": "info",
                            "observed_at_utc": datetime.now(
                                timezone.utc
                            ).isoformat(),
                            "switch_id": key[0],
                            "port_number": key[1],
                            "sample_seconds": round(seconds, 3),
                            "rx_bytes": counters["bytesReceived"],
                            "tx_bytes": counters["bytesSent"],
                            "rx_packets": counters["packetsReceived"],
                            "tx_packets": counters["packetsSent"],
                            "rx_mbps": round(
                                rx_delta * 8 / seconds / 1_000_000,
                                6,
                            ),
                            "tx_mbps": round(
                                tx_delta * 8 / seconds / 1_000_000,
                                6,
                            ),
                            "rx_pps": round(
                                rx_packets_delta / seconds, 3
                            ),
                            "tx_pps": round(
                                tx_packets_delta / seconds, 3
                            ),
                            "message": "ONOS port traffic sample",
                        }
                        attached = host_attachments.get(key)
                        if attached:
                            ips = attached.get("ips") or []
                            macs = attached.get("macs") or []
                            if ips:
                                event["host_ips"] = ips
                                # Only record unambiguous single-host IP; never guess on multi-host ports
                                if len(ips) == 1:
                                    event["source_ip"] = ips[0]
                            if macs:
                                event["host_macs"] = macs

                        try:
                            send_event(event)
                            cycle_events += 1
                            sent += 1
                        except Exception:
                            enqueue_buffered_event(pending_buffer, event, COLLECTOR_STATUS)
                            raise

                    print(
                        "[OK] Cycle={} events_sent={} buffered={} dropped_total={}".format(
                            cycle, cycle_events, len(pending_buffer), COLLECTOR_STATUS["dropped_events_total"]
                        ),
                        flush=True,
                    )

                previous = current
                previous_time = now
                consecutive_errors = 0
                COLLECTOR_STATUS.update({
                    "state": "HEALTHY" if len(pending_buffer) == 0 else "BACKPRESSURE",
                    "cycles": cycle,
                    "events_sent_total": sent,
                    "buffered_events": len(pending_buffer),
                    "buffer_utilization_pct": round((len(pending_buffer) / MAX_BUFFERED_EVENTS) * 100.0, 2),
                    "consecutive_errors": 0,
                    "last_cycle_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    "last_error": None,
                })

            except Exception as error:
                consecutive_errors += 1
                sleep_seconds = min(interval * (2 ** min(consecutive_errors, 3)), 30)
                COLLECTOR_STATUS.update({
                    "state": "DEGRADED",
                    "cycles": cycle,
                    "buffered_events": len(pending_buffer),
                    "buffer_utilization_pct": round((len(pending_buffer) / MAX_BUFFERED_EVENTS) * 100.0, 2),
                    "consecutive_errors": consecutive_errors,
                    "last_cycle_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    "last_error": str(error),
                })
                print(
                    "[ERROR] Cycle={} {} (backoff={}s buffered={} dropped_total={})".format(
                        cycle, error, sleep_seconds, len(pending_buffer), COLLECTOR_STATUS["dropped_events_total"]
                    ),
                    flush=True,
                )
                previous = None
                previous_time = None

            if count == 0 or cycle < count:
                time.sleep(sleep_seconds)
    finally:
        COLLECTOR_STATUS["running"] = False
        _release_collector_lock(lock_handle)

    print("Total events sent:", sent)
    print("Port collector finished.")


def main():
    if sys.version_info[:3] != (3, 10, 10):
        raise SystemExit("Python 3.10.10 required")

    parser = argparse.ArgumentParser()
    parser.add_argument("--interval", type=int, default=15)
    parser.add_argument("--count", type=int, default=3)
    args = parser.parse_args()

    try:
        run_collector(args.interval, args.count)
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nPort collector stopped safely.")
