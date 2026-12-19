from collections import defaultdict
from datetime import datetime, timezone
from heapq import heappop, heappush
import json
import os
from pathlib import Path
import sys
import time
import requests
from requests.auth import HTTPBasicAuth

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sdnflowguard.domain.policies.safety_gate import evaluate_safety_gate  # noqa: E402
from sdnflowguard.infrastructure.configuration.settings import AppSettings  # noqa: E402
from sdnflowguard.observability.structured_logger import generate_request_id  # noqa: E402

try:
    from .database import get_setting_value, record_action
    from .generator import point_to_point_intent
    from .topology import get_topology_data
except ImportError:
    from database import get_setting_value, record_action
    from generator import point_to_point_intent
    from topology import get_topology_data

CONFIG_DIRECTORY = str(Path(__file__).resolve().parent / "generated_intents")


def _resolve_onos_api():
    settings = AppSettings.from_env()
    controller_ip = get_setting_value("SDN Controller IP") or "127.0.0.1"
    elk_ip = get_setting_value("ELK IP Address") or "127.0.0.1"
    base_url = os.environ.get("SDNFLOW_ONOS_URL") or f"http://{controller_ip}:8181/onos/v1"
    user = settings.onos_user or os.environ.get("ONOS_USER") or "onos"
    password = settings.onos_password or os.environ.get("ONOS_PASSWORD") or "rocks"
    auth = HTTPBasicAuth(user, password) if (user or password) else None
    return {
        "settings": settings,
        "controller_ip": controller_ip,
        "elk_ip": elk_ip,
        "base_url": base_url.rstrip("/"),
        "auth": auth,
    }


def _strip_cidr(ip_val):
    if not ip_val:
        return None
    return str(ip_val).split("/")[0].strip()


def log_action(action_type, reason, source_ip, admin_or_automated="Admin"):
    """Utility function to log actions in the database."""
    return record_action(
        action_type=action_type,
        reason=reason,
        source_ip=source_ip or "N/A",
        admin_or_automated=admin_or_automated,
    )


def is_valid_ip(ip):
    """Validate IPv4 address with CIDR suffix (e.g. 10.0.0.1/32)."""
    try:
        if not ip or "/" not in str(ip):
            return False
        base_ip, subnet = str(ip).split("/")
        parts = base_ip.split(".")
        if len(parts) != 4 or not all(0 <= int(part) <= 255 for part in parts):
            return False
        subnet_int = int(subnet)
        return 0 <= subnet_int <= 32
    except (ValueError, IndexError):
        return False


def _utc_now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _evaluate_action_gate(
    action_type,
    target_ip,
    dst_ip=None,
    admin_or_automated="Admin",
    dry_run=None,
    test_only=False,
    operator_authenticated=None,
    source_ip_attributed=False,
    historical_alert_correlation_verified=False,
):
    api_info = _resolve_onos_api()
    is_manual = str(admin_or_automated).lower() == "admin"
    # Fail-safe: never promote an unauthenticated call to operator_authenticated=True
    # simply because SDNFLOW_API_KEY is unset. Callers must pass verified auth explicitly.
    resolved_operator_auth = bool(operator_authenticated) if operator_authenticated is not None else False
    verdict = evaluate_safety_gate(
        action_type=action_type,
        defense_mode=api_info["settings"].defense_mode,
        target_ip=target_ip,
        dst_ip=dst_ip,
        test_only=test_only,
        source_ip_attributed=source_ip_attributed,
        historical_alert_correlation_verified=historical_alert_correlation_verified,
        manual_operator_override=is_manual,
        operator_approved=is_manual,
        operator_authenticated=resolved_operator_auth,
        allowlist_ips=api_info["settings"].allowlist_ips,
        controller_ip=api_info["controller_ip"],
        elk_ip=api_info["elk_ip"],
        explicit_dry_run=dry_run,
    )
    return verdict, api_info


def is_valid_mac(mac):
    """Validate colon-separated IEEE 802 MAC address."""
    if not mac or not isinstance(mac, str):
        return False
    parts = mac.strip().split(":")
    return len(parts) == 6 and all(len(p) == 2 and all(c in "0123456789abcdefABCDEF" for c in p) for p in parts)


def create_acl_rule(
    src_ip=None,
    dst_ip=None,
    src_mac=None,
    dst_mac=None,
    vlan_id=None,
    eth_type="0x0800",
    ip_proto="TCP",
    src_port=None,
    dst_port=None,
    action="ALLOW",
    dry_run=None,
    admin_or_automated="Admin",
    operator_authenticated=None,
    test_only=False,
    source_ip_attributed=False,
    historical_alert_correlation_verified=False,
):
    if src_ip and not is_valid_ip(src_ip):
        return {"status": "VALIDATION_ERROR", "error": f"Invalid source IP address: {src_ip}"}
    if dst_ip and not is_valid_ip(dst_ip):
        return {"status": "VALIDATION_ERROR", "error": f"Invalid destination IP address: {dst_ip}"}
    if src_mac and not is_valid_mac(src_mac):
        return {"status": "VALIDATION_ERROR", "error": f"Invalid source MAC address: {src_mac}"}
    if dst_mac and not is_valid_mac(dst_mac):
        return {"status": "VALIDATION_ERROR", "error": f"Invalid destination MAC address: {dst_mac}"}
    for port_label, port_val in (("source", src_port), ("destination", dst_port)):
        if port_val not in (None, ""):
            try:
                port_num = int(port_val)
                if not (1 <= port_num <= 65535):
                    raise ValueError
            except (TypeError, ValueError):
                return {"status": "VALIDATION_ERROR", "error": f"Invalid {port_label} port: {port_val}"}
    if action not in ["ALLOW", "DENY"]:
        return {"status": "VALIDATION_ERROR", "error": f"Invalid action: {action}"}

    acl_rule = {"action": action}
    if src_ip:
        acl_rule["srcIp"] = src_ip
    if dst_ip:
        acl_rule["dstIp"] = dst_ip
    if src_mac:
        acl_rule["srcMac"] = src_mac
    if dst_mac:
        acl_rule["dstMac"] = dst_mac
    if vlan_id:
        acl_rule["vlanId"] = vlan_id
    if eth_type:
        acl_rule["ethType"] = eth_type
    if ip_proto:
        acl_rule["ipProto"] = ip_proto
    if src_port:
        acl_rule["srcTpPort"] = src_port
    if dst_port:
        acl_rule["dstTpPort"] = dst_port

    criteria = [{"type": "ETH_TYPE", "ethType": eth_type or "0x0800"}]
    if src_ip:
        criteria.append({"type": "IPV4_SRC", "ip": src_ip})
    if dst_ip:
        criteria.append({"type": "IPV4_DST", "ip": dst_ip})
    protocol_number = {"TCP": 6, "UDP": 17, "ICMP": 1}.get(str(ip_proto).upper())
    if protocol_number is not None:
        criteria.append({"type": "IP_PROTO", "protocol": protocol_number})
    if str(ip_proto).upper() in ("TCP", "UDP"):
        if src_port:
            criteria.append({"type": f"{str(ip_proto).upper()}_SRC", "tcpPort" if protocol_number == 6 else "udpPort": int(src_port)})
        if dst_port:
            criteria.append({"type": f"{str(ip_proto).upper()}_DST", "tcpPort" if protocol_number == 6 else "udpPort": int(dst_port)})
    flow_rule_preview = {
        "priority": 40010,
        "timeout": 300,
        "isPermanent": False,
        "deviceId": "of:0000000000000001",
        "selector": {"criteria": criteria},
        "treatment": {
            "instructions": [] if action == "DENY" else [{"type": "OUTPUT", "port": "CONTROLLER"}]
        },
    }

    verdict, api_info = _evaluate_action_gate(
        "block_ip" if action == "DENY" else "allow_ip",
        target_ip=src_ip,
        dst_ip=dst_ip,
        admin_or_automated=admin_or_automated,
        dry_run=dry_run,
        test_only=test_only,
        operator_authenticated=operator_authenticated,
        source_ip_attributed=source_ip_attributed,
        historical_alert_correlation_verified=historical_alert_correlation_verified,
    )
    if not verdict.safety_checks["valid_and_unprotected_target"]:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "REJECTED_BY_SAFETY_GATE",
            "verification_status": "REJECTED_BY_SAFETY_GATE",
            "executed": False,
            "dry_run": verdict.dry_run,
            "defense_mode": verdict.defense_mode,
            "safety_verdict": verdict.to_dict(),
            "acl_rule_preview": acl_rule,
            "flow_rule_preview": flow_rule_preview,
        }

    if verdict.dry_run or not verdict.allowed_to_execute:
        is_approval_blocked = not verdict.dry_run and not verdict.allowed_to_execute
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "verification_status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "executed": False,
            "dry_run": verdict.dry_run,
            "defense_mode": verdict.defense_mode,
            "safety_verdict": verdict.to_dict(),
            "acl_rule_preview": acl_rule,
            "flow_rule_preview": flow_rule_preview,
        }

    url = f"{api_info['base_url']}/acl/rules"
    try:
        requests.post(
            f"{api_info['base_url']}/applications/org.onosproject.acl/active",
            auth=api_info["auth"],
            timeout=5,
        )
        # Prevent duplicate identical ACL rules in ONOS
        existing_rules = list_acl_rules()
        if isinstance(existing_rules, list):
            for rule in existing_rules:
                if not isinstance(rule, dict):
                    continue
                src_match = (not src_ip) or (rule.get("srcIp", "").strip() == src_ip)
                dst_match = (not dst_ip) or (rule.get("dstIp", "").strip() == dst_ip)
                action_match = str(rule.get("action", "")).upper() == action
                if src_match and dst_match and action_match:
                    return {
                        "request_id": generate_request_id(),
                        "timestamp_utc": _utc_now_iso(),
                        "status": "RULE_APPLIED",
                        "controller_accepted": True,
                        "controller_status": 200,
                        "verification_status": "RULE_INSTALLED",
                        "rule_id": rule.get("id"),
                        "executed": True,
                        "dry_run": False,
                        "defense_mode": verdict.defense_mode,
                        "acl_rule": acl_rule,
                        "flow_rule_preview": flow_rule_preview,
                    }
        response = requests.post(url, json=acl_rule, auth=api_info["auth"], timeout=10)
        accepted = response.status_code in (200, 201)
        verification_status = "EXECUTION_FAILED"
        verified_rule_id = None
        if accepted:
            verification_status = "CONTROLLER_ACCEPTED_UNVERIFIED"
            current_rules = list_acl_rules()
            if isinstance(current_rules, list):
                for rule in current_rules:
                    if not isinstance(rule, dict):
                        continue
                    src_match = (not src_ip) or (rule.get("srcIp", "").strip() == src_ip)
                    dst_match = (not dst_ip) or (rule.get("dstIp", "").strip() == dst_ip)
                    action_match = str(rule.get("action", "")).upper() == action
                    if src_match and dst_match and action_match:
                        verification_status = "RULE_INSTALLED"
                        verified_rule_id = rule.get("id")
                        break
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "RULE_APPLIED" if accepted else "EXECUTION_FAILED",
            "controller_accepted": accepted,
            "controller_status": response.status_code,
            "verification_status": verification_status,
            "rule_id": verified_rule_id,
            "executed": accepted,
            "dry_run": False,
            "defense_mode": verdict.defense_mode,
            "acl_rule": acl_rule,
            "flow_rule_preview": flow_rule_preview,
        }
    except requests.exceptions.RequestException as exc:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "EXECUTION_FAILED",
            "controller_accepted": False,
            "verification_status": "EXECUTION_FAILED",
            "executed": False,
            "dry_run": False,
            "error": str(exc),
        }


def block_ip(
    src_ip=None,
    dst_ip=None,
    src_mac=None,
    dst_mac=None,
    vlan_id=None,
    eth_type=None,
    ip_proto=None,
    src_port=None,
    dst_port=None,
    admin_or_automated="Admin",
    dry_run=None,
    test_only=False,
    operator_authenticated=None,
    source_ip_attributed=False,
    historical_alert_correlation_verified=False,
):
    if src_ip and "/" not in str(src_ip):
        src_ip = f"{src_ip}/32"
    if dst_ip and "/" not in str(dst_ip):
        dst_ip = f"{dst_ip}/32"

    verdict, api_info = _evaluate_action_gate(
        "block_ip",
        target_ip=src_ip,
        dst_ip=dst_ip,
        admin_or_automated=admin_or_automated,
        dry_run=dry_run,
        test_only=test_only,
        operator_authenticated=operator_authenticated,
        source_ip_attributed=source_ip_attributed,
        historical_alert_correlation_verified=historical_alert_correlation_verified,
    )

    if not verdict.safety_checks["valid_and_unprotected_target"] or not verdict.safety_checks["not_test_only_alert"]:
        log_action("Block [REJECTED_BY_SAFETY_GATE]", "; ".join(verdict.rejection_reasons),
                   src_ip or dst_ip or "N/A", admin_or_automated)
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "REJECTED_BY_SAFETY_GATE",
            "executed": False,
            "dry_run": verdict.dry_run,
            "defense_mode": verdict.defense_mode,
            "safety_verdict": verdict.to_dict(),
        }

    result = create_acl_rule(
        src_ip=src_ip,
        dst_ip=dst_ip,
        src_mac=src_mac,
        dst_mac=dst_mac,
        vlan_id=vlan_id,
        eth_type=eth_type or "0x0800",
        src_port=src_port,
        dst_port=dst_port,
        ip_proto=ip_proto,
        action="DENY",
        dry_run=verdict.dry_run,
        admin_or_automated=admin_or_automated,
        operator_authenticated=operator_authenticated,
        test_only=test_only,
        source_ip_attributed=source_ip_attributed,
        historical_alert_correlation_verified=historical_alert_correlation_verified,
    )
    outcome = result.get("verification_status") or result.get("status", "UNVERIFIED")
    log_action(f"Block [{outcome}]", f"Block request for {src_ip} to {dst_ip}; protocol={ip_proto or 'ALL'}; {outcome}; executed={result.get('executed', False)}.",
               src_ip or dst_ip or "N/A", admin_or_automated)
    return result


def allow_ip(
    src_ip=None,
    dst_ip=None,
    src_mac=None,
    dst_mac=None,
    vlan_id=None,
    eth_type=None,
    ip_proto=None,
    src_port=None,
    dst_port=None,
    admin_or_automated="Admin",
    dry_run=None,
    operator_authenticated=None,
):
    if src_ip and "/" not in str(src_ip):
        src_ip = f"{src_ip}/32"
    if dst_ip and "/" not in str(dst_ip):
        dst_ip = f"{dst_ip}/32"

    verdict, _ = _evaluate_action_gate(
        "unblock_ip",
        target_ip=src_ip,
        dst_ip=dst_ip,
        admin_or_automated=admin_or_automated,
        dry_run=dry_run,
        operator_authenticated=operator_authenticated,
    )
    if not verdict.safety_checks["valid_and_unprotected_target"]:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "REJECTED_BY_SAFETY_GATE",
            "verification_status": "REJECTED_BY_SAFETY_GATE",
            "executed": False,
            "dry_run": verdict.dry_run,
            "defense_mode": verdict.defense_mode,
            "safety_verdict": verdict.to_dict(),
        }
    mode_tag = " [DRY_RUN]" if (verdict.dry_run or not verdict.allowed_to_execute) else ""
    log_action(
        action_type=f"Allow{mode_tag}",
        reason=f"Allow traffic from {src_ip} to {dst_ip}.{mode_tag}",
        source_ip=src_ip or dst_ip or "N/A",
        admin_or_automated=admin_or_automated,
    )
    return create_acl_rule(
        src_ip=src_ip,
        dst_ip=dst_ip,
        src_mac=src_mac,
        dst_mac=dst_mac,
        vlan_id=vlan_id,
        eth_type=eth_type or "0x0800",
        src_port=src_port,
        dst_port=dst_port,
        ip_proto=ip_proto,
        action="ALLOW",
        dry_run=verdict.dry_run,
        admin_or_automated=admin_or_automated,
        operator_authenticated=operator_authenticated,
    )


def list_acl_rules():
    """Fetch ACL rules from ONOS controller, returning list of rules, or None on controller error."""
    api_info = _resolve_onos_api()
    try:
        url = f"{api_info['base_url']}/acl/rules"
        response = requests.get(url, auth=api_info["auth"], timeout=10)
        if response.status_code == 200:
            return response.json().get("aclRules", [])
        return None
    except requests.exceptions.RequestException:
        return None


def fetch_acl_rules():
    """Fetch ACL rules from ONOS controller, returning (rules_list, success, error_message)."""
    rules = list_acl_rules()
    if rules is not None:
        return rules, True, None
    return [], False, "ONOS controller unavailable or returned error"


def unblock_ip(
    src_ip=None,
    dst_ip=None,
    src_port=None,
    dst_port=None,
    prefix_length="32",
    admin_or_automated="Admin",
    dry_run=None,
    return_structured=False,
    operator_authenticated=None,
):
    if src_ip and "/" not in str(src_ip):
        src_ip = f"{src_ip}/{prefix_length}"
    if dst_ip and "/" not in str(dst_ip):
        dst_ip = f"{dst_ip}/{prefix_length}"

    if src_ip and not is_valid_ip(src_ip):
        err = f"Invalid source IP address: {src_ip}"
        if return_structured:
            return {
                "request_id": generate_request_id(),
                "status": "VALIDATION_ERROR",
                "executed": False,
                "dry_run": bool(dry_run),
                "error": err,
                "message": err,
            }
        return err
    if dst_ip and not is_valid_ip(dst_ip):
        err = f"Invalid destination IP address: {dst_ip}"
        if return_structured:
            return {
                "request_id": generate_request_id(),
                "status": "VALIDATION_ERROR",
                "executed": False,
                "dry_run": bool(dry_run),
                "error": err,
                "message": err,
            }
        return err

    clean_target = _strip_cidr(src_ip or dst_ip)

    verdict, api_info = _evaluate_action_gate(
        "unblock_ip",
        target_ip=src_ip,
        dst_ip=dst_ip,
        admin_or_automated=admin_or_automated,
        dry_run=dry_run,
        operator_authenticated=operator_authenticated,
    )
    if not verdict.safety_checks["valid_and_unprotected_target"]:
        err_msg = "Unblock rejected by Safety Gate (target IP is protected)"
        if return_structured:
            return {
                "request_id": generate_request_id(),
                "status": "REJECTED_BY_SAFETY_GATE",
                "target_ip": clean_target,
                "executed": False,
                "dry_run": verdict.dry_run,
                "defense_mode": verdict.defense_mode,
                "safety_verdict": verdict.to_dict(),
                "message": err_msg,
            }
        return err_msg

    if verdict.dry_run or not verdict.allowed_to_execute:
        is_approval_blocked = not verdict.dry_run and not verdict.allowed_to_execute
        mode_tag = " [APPROVAL_REQUIRED]" if is_approval_blocked else " [ROLLBACK_SIMULATED]"
        log_action(
            action_type=f"Unblock{mode_tag}",
            reason=f"Rollback request from {src_ip} to {dst_ip}.{mode_tag}",
            source_ip=src_ip or dst_ip or "N/A",
            admin_or_automated=admin_or_automated,
        )
        msg = (
            f"Operator authentication required to rollback IP {src_ip or dst_ip}"
            if is_approval_blocked
            else f"[DRY RUN] Simulated unblock for IP {src_ip or dst_ip}"
        )
        if return_structured:
            return {
                "request_id": generate_request_id(),
                "timestamp_utc": _utc_now_iso(),
                "status": "APPROVAL_REQUIRED" if is_approval_blocked else "ROLLBACK_SIMULATED",
                "target_ip": clean_target,
                "executed": False,
                "dry_run": verdict.dry_run,
                "rule_id": None,
                "controller_status": None,
                "verification_result": "APPROVAL_REQUIRED" if is_approval_blocked else "SIMULATED",
                "message": msg,
            }
        return msg

    acl_rules = list_acl_rules()
    if acl_rules is None:
        err_msg = "Cannot communicate with ONOS controller (controller unavailable)"
        log_action(
            action_type="Unblock [CONTROLLER_UNAVAILABLE]",
            reason=f"Rollback failed for {src_ip or dst_ip}: {err_msg}",
            source_ip=src_ip or dst_ip or "N/A",
            admin_or_automated=admin_or_automated,
        )
        if return_structured:
            return {
                "request_id": generate_request_id(),
                "status": "CONTROLLER_UNAVAILABLE",
                "target_ip": clean_target,
                "executed": False,
                "dry_run": False,
                "rule_id": None,
                "controller_status": None,
                "verification_result": "FAILED_CONTROLLER_UNREACHABLE",
                "error": err_msg,
                "message": err_msg,
            }
        return err_msg

    deleted_ids = []
    last_status_code = None
    for rule in acl_rules:
        if isinstance(rule, dict):
            rule_src_ip = rule.get("srcIp", "").strip()
            rule_dst_ip = rule.get("dstIp", "").strip()
            if (src_ip and rule_src_ip == src_ip) or (dst_ip and rule_dst_ip == dst_ip):
                rule_id = rule.get("id")
                delete_url = f"{api_info['base_url']}/acl/rules/{rule_id}"
                try:
                    response = requests.delete(delete_url, auth=api_info["auth"], timeout=10)
                    last_status_code = response.status_code
                    if response.status_code in (200, 204):
                        deleted_ids.append(rule_id)
                    else:
                        fail_msg = f"ONOS failed to delete rule {rule_id}: HTTP {response.status_code}"
                        log_action(
                            action_type="Unblock [ROLLBACK_FAILED]",
                            reason=fail_msg,
                            source_ip=src_ip or dst_ip or "N/A",
                            admin_or_automated=admin_or_automated,
                        )
                        if return_structured:
                            return {
                                "request_id": generate_request_id(),
                                "status": "ROLLBACK_FAILED",
                                "target_ip": clean_target,
                                "executed": False,
                                "dry_run": False,
                                "rule_id": rule_id,
                                "controller_status": response.status_code,
                                "verification_result": "EXECUTION_FAILED",
                                "error": fail_msg,
                                "message": fail_msg,
                            }
                        return fail_msg
                except requests.exceptions.RequestException as exc:
                    err_txt = f"Failed to delete rule {rule_id}: {exc}"
                    log_action(
                        action_type="Unblock [ROLLBACK_FAILED]",
                        reason=err_txt,
                        source_ip=src_ip or dst_ip or "N/A",
                        admin_or_automated=admin_or_automated,
                    )
                    if return_structured:
                        return {
                            "request_id": generate_request_id(),
                            "status": "ROLLBACK_FAILED",
                            "target_ip": clean_target,
                            "executed": False,
                            "dry_run": False,
                            "rule_id": rule_id,
                            "controller_status": None,
                            "verification_result": "EXECUTION_FAILED",
                            "error": str(exc),
                            "message": err_txt,
                        }
                    return err_txt

    if deleted_ids:
        rem_rules = list_acl_rules()
        if rem_rules is None:
            v_result = "CONTROLLER_ACCEPTED_UNVERIFIED"
        else:
            deleted_set = set(deleted_ids)
            still_there = any(
                r.get("id") in deleted_set for r in rem_rules if isinstance(r, dict)
            )
            v_result = "ROLLBACK_VERIFIED" if not still_there else "DELETE_REQUEST_ACCEPTED"
        log_action(
            action_type=f"Unblock [{v_result}]",
            reason=f"Removed ONOS ACL rule(s) {', '.join(str(x) for x in deleted_ids)} for {src_ip or dst_ip}; verification={v_result}.",
            source_ip=src_ip or dst_ip or "N/A",
            admin_or_automated=admin_or_automated,
        )
        msg = f"Successfully unblocked traffic for IP: {src_ip or dst_ip}"
        if return_structured:
            return {
                "request_id": generate_request_id(),
                "timestamp_utc": _utc_now_iso(),
                "status": "ROLLBACK_COMPLETED",
                "target_ip": clean_target,
                "executed": True,
                "dry_run": False,
                "rule_id": deleted_ids[0],
                "deleted_rule_ids": deleted_ids,
                "controller_status": last_status_code,
                "verification_result": v_result,
                "message": msg,
            }
        return msg

    msg = f"No ACL rule found for IP {src_ip or dst_ip}"
    log_action(
        action_type="Unblock [ROLLBACK_SKIPPED_NO_RULE]",
        reason=msg,
        source_ip=src_ip or dst_ip or "N/A",
        admin_or_automated=admin_or_automated,
    )
    if return_structured:
        return {
            "request_id": generate_request_id(),
            "status": "ROLLBACK_SKIPPED_NO_RULE",
            "target_ip": clean_target,
            "executed": False,
            "dry_run": False,
            "rule_id": None,
            "controller_status": None,
            "verification_result": "RULE_NOT_FOUND",
            "message": msg,
        }
    return msg


def redirect_traffic(
    src_ip,
    dest_ip,
    ingress_port,
    egress_port,
    device_id,
    config_name="redirect_intent",
    admin_or_automated="Admin",
    dry_run=None,
    operator_authenticated=None,
):
    if src_ip and "/" not in str(src_ip):
        src_ip = f"{src_ip}/32"
    if dest_ip and "/" not in str(dest_ip):
        dest_ip = f"{dest_ip}/32"
    if not is_valid_ip(src_ip) or not is_valid_ip(dest_ip):
        return {"status": "VALIDATION_ERROR", "error": "Invalid source or destination IP"}

    dest_ip_without_cidr = dest_ip.split("/")[0]
    verdict, api_info = _evaluate_action_gate(
        "redirect_traffic",
        src_ip,
        admin_or_automated=admin_or_automated,
        dry_run=dry_run,
        operator_authenticated=operator_authenticated,
    )
    if not verdict.safety_checks["valid_and_unprotected_target"]:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "REJECTED_BY_SAFETY_GATE",
            "verification_status": "REJECTED_BY_SAFETY_GATE",
            "executed": False,
            "dry_run": verdict.dry_run,
            "defense_mode": verdict.defense_mode,
            "safety_verdict": verdict.to_dict(),
        }
    mode_tag = " [DRY_RUN]" if verdict.dry_run else ""
    log_action(
        action_type=f"Redirect{mode_tag}",
        reason=f"Redirected traffic from {src_ip} to {dest_ip}.{mode_tag}",
        source_ip=src_ip,
        admin_or_automated=admin_or_automated,
    )

    intent = {
        "type": "PointToPointIntent",
        "priority": 40000,
        "appId": "org.onosproject.cli",
        "selector": {
            "criteria": [
                {"type": "ETH_TYPE", "ethType": "0x0800"},
                {"type": "IPV4_SRC", "ip": src_ip},
            ]
        },
        "treatment": {
            "instructions": [
                {"type": "L3MODIFICATION", "subtype": "IPV4_DST", "ip": dest_ip_without_cidr}
            ]
        },
        "ingressPoint": {"port": ingress_port, "device": device_id},
        "egressPoint": {"port": egress_port, "device": device_id},
    }

    if verdict.dry_run or not verdict.allowed_to_execute:
        is_approval_blocked = not verdict.dry_run and not verdict.allowed_to_execute
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "verification_status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "executed": False,
            "dry_run": verdict.dry_run,
            "defense_mode": verdict.defense_mode,
            "safety_verdict": verdict.to_dict(),
            "intent_preview": intent,
        }

    os.makedirs(CONFIG_DIRECTORY, exist_ok=True)
    file_path = os.path.join(CONFIG_DIRECTORY, f"{config_name}.json")
    with open(file_path, "w", encoding="utf-8") as json_file:
        json.dump(intent, json_file, indent=4)

    headers = {"Content-Type": "application/json"}
    try:
        response = requests.post(
            f"{api_info['base_url']}/intents",
            headers=headers,
            data=json.dumps(intent),
            auth=api_info["auth"],
            timeout=10,
        )
        accepted = response.status_code == 201
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "RULE_APPLIED" if accepted else "EXECUTION_FAILED",
            "controller_accepted": accepted,
            "controller_status": response.status_code,
            "verification_status": "CONTROLLER_ACCEPTED_UNVERIFIED" if accepted else "EXECUTION_FAILED",
            "executed": accepted,
            "dry_run": False,
        }
    except requests.exceptions.RequestException as exc:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "EXECUTION_FAILED",
            "controller_accepted": False,
            "verification_status": "EXECUTION_FAILED",
            "executed": False,
            "dry_run": False,
            "error": str(exc),
        }


def rate_limit_for_host(host_ip, rate_limit_bps, admin_or_automated="Admin", dry_run=None, test_only=False, operator_authenticated=None):
    verdict, api_info = _evaluate_action_gate(
        "throttle_traffic",
        host_ip,
        admin_or_automated=admin_or_automated,
        dry_run=dry_run,
        test_only=test_only,
        operator_authenticated=operator_authenticated,
    )
    if not verdict.safety_checks["valid_and_unprotected_target"] or not verdict.safety_checks["not_test_only_alert"]:
        return {
            "request_id": generate_request_id(),
            "status": "REJECTED_BY_SAFETY_GATE",
            "executed": False,
            "dry_run": verdict.dry_run,
            "safety_verdict": verdict.to_dict(),
        }

    try:
        rate_bps_int = int(rate_limit_bps)
        if rate_bps_int <= 0:
            return {
                "request_id": generate_request_id(),
                "status": "VALIDATION_ERROR",
                "executed": False,
                "error": f"rateLimitBps must be a positive integer, got: {rate_limit_bps}",
            }
    except (ValueError, TypeError):
        return {
            "request_id": generate_request_id(),
            "status": "VALIDATION_ERROR",
            "executed": False,
            "error": f"Invalid rateLimitBps: {rate_limit_bps}",
        }

    # Unit conversion: ONOS Meter.Unit uses "KB_PER_SEC" which represents Kilo-bits per second (kbps),
    # matching OpenFlow 1.3 specification (OFPMC_KBPS: 1 kbps = 1000 bps).
    # Note: In ONOS Meter.Unit, "KB_PER_SEC" means kilobits/second, NOT kilobytes/second.
    # Convert input bps to kbps (KB_PER_SEC) with a 1 kbps minimum lower bound.
    rate_kb_per_sec = max(1, int(round(rate_bps_int / 1000.0)))

    if verdict.dry_run or not verdict.allowed_to_execute:
        is_approval_blocked = not verdict.dry_run and not verdict.allowed_to_execute
        log_action(
            action_type="Rate Limit [DRY_RUN]",
            reason=f"Simulated rate limit for {host_ip} to {rate_limit_bps} bps ({rate_kb_per_sec} kbps / KB_PER_SEC).",
            source_ip=host_ip,
            admin_or_automated=admin_or_automated,
        )
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "verification_status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "executed": False,
            "dry_run": verdict.dry_run,
            "defense_mode": verdict.defense_mode,
            "safety_verdict": verdict.to_dict(),
            "rate_limit_bps": rate_bps_int,
            "rate_kb_per_sec": rate_kb_per_sec,
        }

    try:
        topology_data = get_topology_data()
    except Exception as exc:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "EXECUTION_FAILED",
            "controller_accepted": False,
            "verification_status": "EXECUTION_FAILED",
            "executed": False,
            "dry_run": False,
            "error": str(exc),
        }
    hosts = topology_data.get("hosts", [])
    target_host = next((host for host in hosts if host_ip in host.get("ipAddresses", [])), None)
    if not target_host:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "HOST_NOT_FOUND",
            "executed": False,
            "dry_run": False,
        }

    host_mac = target_host.get("mac")
    locations = target_host.get("locations", [])
    if not host_mac or not locations:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "INCOMPLETE_HOST_LOCATION",
            "executed": False,
            "dry_run": False,
        }

    closest_location = locations[0]
    device_id = closest_location.get("elementId")
    inbound_port = closest_location.get("port")

    log_action(
        action_type="Rate Limit",
        reason=f"Rate limited {host_ip} ({host_mac}) to {rate_limit_bps} bps ({rate_kb_per_sec} kbps / KB_PER_SEC).",
        source_ip=host_ip,
        admin_or_automated=admin_or_automated,
    )

    meter_id = str(int(time.time()))
    meter_config = {
        "deviceId": device_id,
        "meterId": meter_id,
        "unit": "KB_PER_SEC",
        "bands": [{"type": "DROP", "rate": rate_kb_per_sec, "burstSize": max(100, int(rate_kb_per_sec // 2))}],
    }
    meter_url = f"{api_info['base_url']}/meters/{device_id}"
    try:
        meter_response = requests.post(meter_url, json=meter_config, auth=api_info["auth"], timeout=10)
        if meter_response.status_code != 201:
            return {
                "request_id": generate_request_id(),
                "timestamp_utc": _utc_now_iso(),
                "status": "EXECUTION_FAILED",
                "controller_accepted": False,
                "controller_status": meter_response.status_code,
                "verification_status": "EXECUTION_FAILED",
                "executed": False,
                "dry_run": False,
                "error": meter_response.text,
            }

        # Prefer ONOS Location header to identify exact newly created meter ID; fallback to meter list lookup.
        resolved_meter_id = None
        location_header = (meter_response.headers or {}).get("Location") or (meter_response.headers or {}).get("location")
        if location_header:
            candidate_id = str(location_header).rstrip("/").split("/")[-1]
            if candidate_id:
                resolved_meter_id = candidate_id

        if not resolved_meter_id:
            meters_response = requests.get(meter_url, auth=api_info["auth"], timeout=10)
            if meters_response.status_code == 200:
                meters = meters_response.json().get("meters", [])
                latest_meter = next(
                    (m for m in reversed(meters) if m.get("bands", [{}])[0].get("rate") == rate_kb_per_sec),
                    None,
                )
                if latest_meter:
                    resolved_meter_id = latest_meter.get("id")

        if not resolved_meter_id:
            return {
                "request_id": generate_request_id(),
                "timestamp_utc": _utc_now_iso(),
                "status": "EXECUTION_FAILED",
                "controller_accepted": True,
                "verification_status": "METER_ID_UNRESOLVED",
                "executed": False,
                "dry_run": False,
                "error": "ONOS created meter but meter ID could not be resolved for flow binding.",
            }

        flow_rule = {
            "priority": 41000,
            "timeout": 0,
            "isPermanent": True,
            "deviceId": device_id,
            "treatment": {
                "instructions": [
                    {"type": "METER", "meterId": resolved_meter_id},
                    {"type": "OUTPUT", "port": inbound_port},
                ]
            },
            "selector": {
                "criteria": [
                    {"type": "ETH_TYPE", "ethType": "0x0800"},
                    {"type": "ETH_DST", "mac": host_mac},
                ]
            },
        }
        flow_url = f"{api_info['base_url']}/flows/{device_id}"
        flow_response = requests.post(flow_url, json=flow_rule, auth=api_info["auth"], timeout=10)
        accepted = flow_response.status_code == 201
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "RULE_APPLIED" if accepted else "EXECUTION_FAILED",
            "controller_accepted": accepted,
            "controller_status": flow_response.status_code,
            "verification_status": "CONTROLLER_ACCEPTED_UNVERIFIED" if accepted else "EXECUTION_FAILED",
            "device_id": device_id,
            "meter_id": resolved_meter_id,
            "rate_limit_bps": rate_bps_int,
            "rate_kb_per_sec": rate_kb_per_sec,
            "executed": accepted,
            "dry_run": False,
        }
    except requests.exceptions.RequestException as exc:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "EXECUTION_FAILED",
            "controller_accepted": False,
            "verification_status": "EXECUTION_FAILED",
            "executed": False,
            "dry_run": False,
            "error": str(exc),
        }


def calculate_shortest_path(src_device_id, dst_device_id, links):
    """Calculate the shortest path between two devices using Dijkstra's algorithm."""
    graph = defaultdict(list)
    for link in links:
        src = link["src"]
        dst = link["dst"]
        latency = float(link.get("annotations", {}).get("latency", 1))
        graph[src["device"]].append((latency, dst["device"], src["port"], dst["port"]))
        graph[dst["device"]].append((latency, src["device"], dst["port"], src["port"]))

    queue = [(0, src_device_id, [])]
    visited = set()
    while queue:
        latency, device, path = heappop(queue)
        if device in visited:
            continue
        visited.add(device)
        path = path + [device]
        if device == dst_device_id:
            return path
        for next_latency, next_device, _, _ in graph[device]:
            if next_device not in visited:
                heappush(queue, (latency + next_latency, next_device, path))
    return []


def create_point_to_point_intents(
    source_ip,
    destination_ip,
    src_device,
    dst_device,
    src_port,
    dst_port,
    destination_mac=None,
    app_id="org.onosproject.cli",
    priority=40000,
):
    return point_to_point_intent(
        source_ip=source_ip,
        destination_ip=destination_ip,
        src_device=src_device,
        dst_device=dst_device,
        src_port=src_port,
        dst_port=dst_port,
        destination_mac=destination_mac,
        app_id=app_id,
        priority=priority,
    )


def redirect_traffic_full(
    source_ip,
    honeypot_ip,
    admin_or_automated="Admin",
    dry_run=None,
    test_only=False,
    operator_authenticated=None,
):
    verdict, _ = _evaluate_action_gate(
        "redirect_traffic",
        source_ip,
        admin_or_automated=admin_or_automated,
        dry_run=dry_run,
        test_only=test_only,
        operator_authenticated=operator_authenticated,
    )
    if not verdict.safety_checks["valid_and_unprotected_target"] or not verdict.safety_checks["not_test_only_alert"]:
        return {
            "request_id": generate_request_id(),
            "status": "REJECTED_BY_SAFETY_GATE",
            "executed": False,
            "dry_run": verdict.dry_run,
            "safety_verdict": verdict.to_dict(),
        }

    mode_tag = " [DRY_RUN]" if (verdict.dry_run or not verdict.allowed_to_execute) else ""
    log_action(
        action_type=f"Redirect{mode_tag}",
        reason=f"Redirected traffic from {source_ip} to {honeypot_ip}.{mode_tag}",
        source_ip=source_ip,
        admin_or_automated=admin_or_automated,
    )

    if verdict.dry_run or not verdict.allowed_to_execute:
        is_approval_blocked = not verdict.dry_run and not verdict.allowed_to_execute
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "verification_status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "executed": False,
            "dry_run": verdict.dry_run,
            "defense_mode": verdict.defense_mode,
            "safety_verdict": verdict.to_dict(),
        }

    try:
        topology_data = get_topology_data()
    except Exception as exc:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "EXECUTION_FAILED",
            "controller_accepted": False,
            "verification_status": "EXECUTION_FAILED",
            "executed": False,
            "dry_run": False,
            "error": str(exc),
        }
    links = topology_data.get("links", [])
    hosts = topology_data.get("hosts", [])
    source_host = next((host for host in hosts if source_ip in host.get("ipAddresses", [])), None)
    honeypot_host = next((host for host in hosts if honeypot_ip in host.get("ipAddresses", [])), None)
    if not source_host or not honeypot_host:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "HOST_NOT_FOUND",
            "executed": False,
            "dry_run": False,
        }

    src_location = source_host["locations"][0]
    dst_location = honeypot_host["locations"][0]
    src_device_id = src_location["elementId"]
    src_port = src_location["port"]
    dst_device_id = dst_location["elementId"]
    dst_port = dst_location["port"]

    path = calculate_shortest_path(src_device_id, dst_device_id, links)
    if not path:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "NO_PATH_FOUND",
            "executed": False,
            "dry_run": False,
        }

    applied = create_point_to_point_intents(
        source_ip=source_ip,
        destination_ip=honeypot_ip,
        src_device=src_device_id,
        dst_device=dst_device_id,
        src_port=src_port,
        dst_port=dst_port,
        destination_mac=honeypot_host.get("mac"),
    )
    return {
        "request_id": generate_request_id(),
        "timestamp_utc": _utc_now_iso(),
        "status": "RULE_APPLIED" if applied else "EXECUTION_FAILED",
        "controller_accepted": bool(applied),
        "verification_status": "CONTROLLER_ACCEPTED_UNVERIFIED" if applied else "EXECUTION_FAILED",
        "executed": bool(applied),
        "dry_run": False,
    }


def redirect_to_intermediate_ovs(
    source_ip,
    ovs_id,
    admin_or_automated="Admin",
    dry_run=None,
    test_only=False,
    operator_authenticated=None,
):
    verdict, api_info = _evaluate_action_gate(
        "redirect_traffic",
        source_ip,
        admin_or_automated=admin_or_automated,
        dry_run=dry_run,
        test_only=test_only,
        operator_authenticated=operator_authenticated,
    )
    if not verdict.safety_checks["valid_and_unprotected_target"] or not verdict.safety_checks["not_test_only_alert"]:
        return {
            "request_id": generate_request_id(),
            "status": "REJECTED_BY_SAFETY_GATE",
            "executed": False,
            "dry_run": verdict.dry_run,
            "safety_verdict": verdict.to_dict(),
        }

    mode_tag = " [DRY_RUN]" if (verdict.dry_run or not verdict.allowed_to_execute) else ""
    log_action(
        action_type=f"Redirect{mode_tag}",
        reason=f"Redirected traffic from {source_ip} to intermediate switch {ovs_id}.{mode_tag}",
        source_ip=source_ip,
        admin_or_automated=admin_or_automated,
    )

    if verdict.dry_run or not verdict.allowed_to_execute:
        is_approval_blocked = not verdict.dry_run and not verdict.allowed_to_execute
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "verification_status": "APPROVAL_REQUIRED" if is_approval_blocked else "DRY_RUN_SIMULATED",
            "executed": False,
            "dry_run": verdict.dry_run,
            "defense_mode": verdict.defense_mode,
            "safety_verdict": verdict.to_dict(),
        }

    try:
        topology_data = get_topology_data()
    except Exception as exc:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "EXECUTION_FAILED",
            "controller_accepted": False,
            "verification_status": "EXECUTION_FAILED",
            "executed": False,
            "dry_run": False,
            "error": str(exc),
        }
    devices = topology_data.get("devices", [])
    links = topology_data.get("links", [])
    hosts = topology_data.get("hosts", [])

    source_host = next((host for host in hosts if source_ip in host.get("ipAddresses", [])), None)
    intermediate_switch = next((device for device in devices if device["id"] == ovs_id), None)
    if not source_host or not intermediate_switch:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "TOPOLOGY_ENTITY_NOT_FOUND",
            "executed": False,
            "dry_run": False,
        }

    source_location = source_host.get("locations", [])[0]
    src_device_id = source_location.get("elementId")
    ingress_port = source_location.get("port")
    intermediate_device_id = intermediate_switch["id"]

    link_to_intermediate = next(
        (
            l
            for l in links
            if l["src"]["device"] == src_device_id and l["dst"]["device"] == intermediate_device_id
        ),
        None,
    )
    if not link_to_intermediate:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "NO_DIRECT_LINK",
            "executed": False,
            "dry_run": False,
        }

    egress_port = link_to_intermediate["src"]["port"]
    intent = {
        "type": "PointToPointIntent",
        "appId": "org.onosproject.cli",
        "priority": 200,
        "selector": {
            "criteria": [
                {"type": "ETH_TYPE", "ethType": "0x0800"},
                {"type": "IPV4_SRC", "ip": f"{source_ip}/32"},
            ]
        },
        "ingressPoint": {"port": str(ingress_port), "device": src_device_id},
        "egressPoint": {"port": str(egress_port), "device": src_device_id},
    }
    headers = {"Content-Type": "application/json"}
    url = f"{api_info['base_url']}/intents"
    try:
        response = requests.post(
            url,
            headers=headers,
            data=json.dumps(intent),
            auth=api_info["auth"],
            timeout=10,
        )
        accepted = response.status_code == 201
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "RULE_APPLIED" if accepted else "EXECUTION_FAILED",
            "controller_accepted": accepted,
            "controller_status": response.status_code,
            "verification_status": "CONTROLLER_ACCEPTED_UNVERIFIED" if accepted else "EXECUTION_FAILED",
            "executed": accepted,
            "dry_run": False,
        }
    except requests.exceptions.RequestException as exc:
        return {
            "request_id": generate_request_id(),
            "timestamp_utc": _utc_now_iso(),
            "status": "EXECUTION_FAILED",
            "controller_accepted": False,
            "verification_status": "EXECUTION_FAILED",
            "executed": False,
            "dry_run": False,
            "error": str(exc),
        }
