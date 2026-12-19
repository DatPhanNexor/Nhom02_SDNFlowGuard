---
trigger: model_decision
description: ONOS 2.7 and OpenFlow 1.3 semantic fidelity rules
---

# SDN & OpenFlow 1.3 Rules
- ONOS REST API (`/onos/v1/*`) is authoritative for switches, hosts, links, and live flow rules.
- Preserve OpenFlow 1.3 match semantics in `backend/app/flow_parser.py`: `IPV4_SRC`/`IPV6_SRC`/`IPV4_DST`/`IPV6_DST` preserve CIDR; `ETH_SRC`/`ETH_DST` remain MAC; absent IP stays `None` (`N/A` in UI).
- Never infer IP selectors from topology/ARP into OpenFlow flow rules, and never call an OpenFlow rule snapshot a network session.
- Never treat flow `bytes` as instantaneous `bandwidth` (bps/Mbps); bandwidth requires counter deltas over measured time intervals.
- Never delete ACL rules belonging to unrelated ONOS applications; distinguish `RULE_INSTALLED` from `DATAPLANE_VERIFIED` and `ROLLBACK_VERIFIED`.
