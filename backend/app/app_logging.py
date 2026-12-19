import os
import requests

try:
    from .database import (
        get_setting_value,
        mark_flow_sync_error,
        sync_flows_snapshot,
    )
    from .flow_parser import parse_onos_flow
except ImportError:
    from database import (
        get_setting_value,
        mark_flow_sync_error,
        sync_flows_snapshot,
    )
    from flow_parser import parse_onos_flow


def _resolve_onos_flows_config():
    controller_ip = get_setting_value("SDN Controller IP") or "127.0.0.1"
    base_url = os.environ.get("SDNFLOW_ONOS_URL") or f"http://{controller_ip}:8181/onos/v1"
    user = os.environ.get("SDNFLOW_ONOS_USER") or os.environ.get("ONOS_USER") or "onos"
    password = os.environ.get("SDNFLOW_ONOS_PASSWORD") or os.environ.get("ONOS_PASSWORD") or "rocks"
    return f"{base_url.rstrip('/')}/flows", (user, password)


def fetch_flows_from_onos():
    """Fetch raw OpenFlow rule entries from ONOS REST API."""
    url, auth = _resolve_onos_flows_config()
    try:
        response = requests.get(url, auth=auth, timeout=10)
        if response.status_code == 200:
            return response.json().get("flows", [])
        raise RuntimeError(
            f"Failed to fetch flows. Status code: {response.status_code}, Message: {response.text}"
        )
    except Exception as exc:
        raise RuntimeError(f"Error fetching flows from ONOS: {exc}") from exc


def filter_flows(raw_flows):
    """Parse raw ONOS flow rules using the canonical OpenFlow 1.3 flow parser."""
    parsed = []
    for flow in raw_flows or []:
        if not isinstance(flow, dict):
            continue
        parsed.append(parse_onos_flow(flow))
    return parsed


def log_flows_to_database(reconcile_missing=True):
    """Retrieve live flow rules from ONOS, parse canonically, and reconcile into SQLite history."""
    try:
        raw_flows = fetch_flows_from_onos()
        parsed_flows = filter_flows(raw_flows)
        sync_result = sync_flows_snapshot(
            parsed_flows,
            source="ONOS",
            reconcile_missing=reconcile_missing,
        )
        return {
            "flows": parsed_flows,
            "sync": sync_result,
        }
    except Exception as exc:
        try:
            mark_flow_sync_error(str(exc))
        except Exception:
            pass
        raise
