import os
from datetime import datetime, timezone
from elasticsearch import Elasticsearch
import requests


def _lookup_onos_host_ports(ip_address):
    """Resolve current (switch_id, port_number) locations for ip_address from ONOS /hosts."""
    base = (os.environ.get("SDNFLOW_ONOS_URL") or "http://127.0.0.1:8181/onos/v1").rstrip("/")
    auth = (
        os.environ.get("SDNFLOW_ONOS_USER") or os.environ.get("ONOS_USER") or "onos",
        os.environ.get("SDNFLOW_ONOS_PASSWORD") or os.environ.get("ONOS_PASSWORD") or "rocks",
    )
    locations = []
    try:
        resp = requests.get(f"{base}/hosts", auth=auth, timeout=4)
        resp.raise_for_status()
        for host in resp.json().get("hosts", []):
            ips = host.get("ipAddresses") or []
            if ip_address in ips:
                for loc in host.get("locations", []):
                    elem = loc.get("elementId")
                    port = loc.get("port")
                    if elem and port is not None:
                        locations.append((str(elem), str(port)))
    except (requests.RequestException, ValueError, TypeError):
        pass
    return locations


def _extract_explicit_ip(doc):
    """Return an explicitly recorded IP from the document without fabricating from query input."""
    direct_src = doc.get("source_ip")
    if isinstance(direct_src, str) and direct_src.strip() and direct_src.strip() not in ("0.0.0.0", "Unknown", "N/A"):
        return direct_src.strip(), "EXPLICIT_IP"
    if isinstance(doc.get("source"), dict) and doc["source"].get("ip"):
        return str(doc["source"]["ip"]).strip(), "EXPLICIT_IP"
    if isinstance(doc.get("client"), dict) and doc["client"].get("ip"):
        return str(doc["client"]["ip"]).strip(), "EXPLICIT_IP"
    if isinstance(doc.get("client_ip"), str) and doc["client_ip"].strip():
        return doc["client_ip"].strip(), "EXPLICIT_IP"
    host_ips = doc.get("host_ips")
    if isinstance(host_ips, list):
        clean_ips = [str(x).strip() for x in host_ips if x and str(x).strip() not in ("0.0.0.0", "Unknown")]
        if len(clean_ips) == 1:
            return clean_ips[0], "HOST_ATTACHMENT_AT_OBSERVATION"
        if len(clean_ips) > 1:
            return None, "AMBIGUOUS_MULTI_HOST_PORT"
    return None, "TOPOLOGY_CORRELATED_AT_QUERY_TIME"


def _normalize_sdn_doc(doc, queried_ip=None):
    """Normalize ECS-compatible metadata strictly from observed fields (never fabricate source.ip)."""
    normalized = dict(doc)
    explicit_ip, attribution_status = _extract_explicit_ip(doc)
    normalized["attribution_status"] = attribution_status
    if queried_ip:
        normalized["queried_ip"] = queried_ip

    if not isinstance(normalized.get("source"), dict):
        normalized["source_label"] = normalized.get("source")
        normalized["source"] = {"ip": explicit_ip}
    elif "ip" not in normalized["source"]:
        normalized["source"] = {**normalized["source"], "ip": explicit_ip}

    if not isinstance(normalized.get("client"), dict):
        normalized["client"] = {"ip": explicit_ip}

    if not isinstance(normalized.get("destination"), dict):
        dst_ip = doc.get("destination_ip")
        normalized["destination"] = {
            "ip": dst_ip if dst_ip and str(dst_ip).strip() not in ("0.0.0.0", "Unknown") else None
        }

    if not isinstance(normalized.get("network"), dict):
        rx_b = doc.get("rx_bytes")
        tx_b = doc.get("tx_bytes")
        rx_p = doc.get("rx_packets")
        tx_p = doc.get("tx_packets")
        total_b = (int(rx_b or 0) + int(tx_b or 0)) if (rx_b is not None or tx_b is not None) else None
        total_p = (int(rx_p or 0) + int(tx_p or 0)) if (rx_p is not None or tx_p is not None) else None
        normalized["network"] = {
            "bytes": total_b,
            "packets": total_p,
            "transport": doc.get("protocol") or "OpenFlow",
        }

    if not isinstance(normalized.get("event"), dict):
        summary = doc.get("message") or doc.get("event_type") or "sdnflowguard_telemetry"
        if doc.get("switch_id") and doc.get("port_number") is not None:
            summary = f"{summary} ({doc.get('switch_id')}:{doc.get('port_number')} rx={doc.get('rx_pps', 0)} pps)"
        normalized["event"] = {"action": summary}

    return normalized


def _build_sdn_query(
    ip_address=None,
    mac_address=None,
    switch_id=None,
    port_number=None,
    event_type=None,
    correlation_id=None,
    start_utc=None,
    end_utc=None,
    host_locations=None,
):
    filters = []
    should = []

    if ip_address:
        should.extend([
            {"term": {"source_ip.keyword": ip_address}},
            {"term": {"destination_ip.keyword": ip_address}},
            {"term": {"host_ips.keyword": ip_address}},
            {"term": {"client.ip.keyword": ip_address}},
            {"term": {"host.ip.keyword": ip_address}},
            {"term": {"server.ip.keyword": ip_address}},
            {"term": {"client_ip.keyword": ip_address}},
        ])
        for sw_id, port_num in (host_locations or []):
            should.append({
                "bool": {
                    "filter": [
                        {"term": {"switch_id.keyword": sw_id}},
                        {"term": {"port_number.keyword": port_num}},
                    ]
                }
            })

    if mac_address:
        filters.append({
            "bool": {
                "should": [
                    {"term": {"source_mac.keyword": mac_address}},
                    {"term": {"host_macs.keyword": mac_address}},
                ],
                "minimum_should_match": 1,
            }
        })
    if switch_id:
        filters.append({"term": {"switch_id.keyword": switch_id}})
    if port_number is not None and str(port_number).strip():
        filters.append({"term": {"port_number.keyword": str(port_number).strip()}})
    if event_type:
        filters.append({"term": {"event_type.keyword": event_type}})
    if correlation_id:
        filters.append({
            "bool": {
                "should": [
                    {"term": {"correlation_id.keyword": correlation_id}},
                    {"term": {"alert_key.keyword": correlation_id}},
                    {"term": {"event_id.keyword": correlation_id}},
                ],
                "minimum_should_match": 1,
            }
        })
    if start_utc or end_utc:
        ts_range = {}
        if start_utc:
            ts_range["gte"] = start_utc
        if end_utc:
            ts_range["lte"] = end_utc
        filters.append({"range": {"@timestamp": ts_range}})

    bool_q = {}
    if filters:
        bool_q["filter"] = filters
    if should:
        bool_q["should"] = should
        bool_q["minimum_should_match"] = 1

    return {
        "query": {"bool": bool_q} if bool_q else {"match_all": {}},
        "sort": [{"@timestamp": {"order": "desc"}}],
    }


def search_sdn_telemetry(
    elk_host,
    username,
    password,
    *,
    ip_address=None,
    mac_address=None,
    switch_id=None,
    port_number=None,
    event_type=None,
    correlation_id=None,
    start_utc=None,
    end_utc=None,
    limit=50,
    include_topology_fallback=True,
):
    """Search sdnflowguard-events-* with honest status classification and zero fabricated IP attribution."""
    kwargs = {}
    if username and password:
        kwargs["basic_auth"] = (username, password)

    es = Elasticsearch(elk_host, **kwargs)
    if not es.ping():
        return {
            "status": "OFFLINE",
            "queried_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "count": 0,
            "data": [],
            "error": f"Unable to connect to Elasticsearch at {elk_host}",
        }

    host_locations = _lookup_onos_host_ports(ip_address) if (ip_address and include_topology_fallback) else []
    query = _build_sdn_query(
        ip_address=ip_address,
        mac_address=mac_address,
        switch_id=switch_id,
        port_number=port_number,
        event_type=event_type,
        correlation_id=correlation_id,
        start_utc=start_utc,
        end_utc=end_utc,
        host_locations=host_locations,
    )
    bounded_limit = max(1, min(int(limit or 50), 500))
    try:
        response = es.search(index="sdnflowguard-events-*", body=query, size=bounded_limit)
        hits = [_normalize_sdn_doc(hit["_source"], ip_address) for hit in response["hits"]["hits"]]
        return {
            "status": "HEALTHY" if hits else "NO_DATA",
            "queried_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "count": len(hits),
            "topology_locations_used": [{"switch_id": s, "port_number": p} for s, p in host_locations],
            "data": hits,
        }
    except Exception as exc:
        return {
            "status": "QUERY_ERROR",
            "queried_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "count": 0,
            "data": [],
            "error": str(exc),
        }


def get_documents_by_ip(elk_host, username, password, ip_address):
    """Retrieve documents from Elasticsearch indices matching ip_address without fabricating source.ip."""
    kwargs = {}
    if username and password:
        kwargs["basic_auth"] = (username, password)

    es = Elasticsearch(elk_host, **kwargs)
    if not es.ping():
        raise ConnectionError(f"Unable to connect to Elasticsearch at {elk_host}")

    host_locations = _lookup_onos_host_ports(ip_address)
    indices_and_queries = {
        "sdnflowguard-events-*": _build_sdn_query(
            ip_address=ip_address,
            host_locations=host_locations,
        ),
        "ad-logs*": {
            "query": {"match": {"host.ip.keyword": ip_address}},
            "sort": [{"@timestamp": {"order": "desc"}}],
        },
        "dns-logs*": {
            "query": {"match": {"host.ip.keyword": ip_address}},
            "sort": [{"@timestamp": {"order": "desc"}}],
        },
        "elastiflow*": {
            "query": {"match": {"client.ip.keyword": ip_address}},
            "sort": [{"@timestamp": {"order": "desc"}}],
        },
        "cowrie-logs*": {
            "query": {"match": {"host.ip.keyword": ip_address}},
            "sort": [{"@timestamp": {"order": "desc"}}],
        },
    }

    results = {}
    for index, query in indices_and_queries.items():
        try:
            response = es.search(index=index, body=query, size=50)
            hits = [hit["_source"] for hit in response["hits"]["hits"]]
            if index == "sdnflowguard-events-*":
                hits = [_normalize_sdn_doc(doc, ip_address) for doc in hits]
            results[index] = hits
        except Exception as exc:
            results[index] = f"Error querying index: {str(exc)}"
    return results
