"""Enterprise regression tests: SQLite migration, flow upsert/tombstones, ELK attribution, and Safety Gate."""

import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = BACKEND_ROOT / "app"
for p in (str(BACKEND_ROOT), str(APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app import database, query_elastic  # noqa: E402
from app.flow_parser import parse_onos_flow  # noqa: E402
from run import app, _store_detector_alert  # noqa: E402
from sdnflowguard.domain.models import DefenseMode  # noqa: E402
from sdnflowguard.domain.policies.safety_gate import evaluate_safety_gate  # noqa: E402
from sdnflowguard.infrastructure.persistence.sqlite_repository import SQLiteRepository  # noqa: E402


class TestStoredFlowsAndEnterpriseHardening(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "enterprise_test.db"
        self._env = patch.dict(
            os.environ,
            {
                "SDNFLOW_DB_PATH": str(self.db_path),
                "SDNFLOW_DEFENSE_MODE": "DRY_RUN",
                "SDNFLOW_API_KEY": "",
            },
        )
        self._env.start()
        database.init_db()
        app.testing = True
        self.client = app.test_client()

    def tearDown(self):
        self._env.stop()
        self._tmpdir.cleanup()

    def test_legacy_database_migration_preserves_all_rows_and_backup_restore(self):
        legacy_db = Path(self._tmpdir.name) / "legacy.db"
        con = sqlite3.connect(str(legacy_db))
        con.executescript(
            """
            CREATE TABLE settings (setting_id INT PRIMARY KEY, key VARCHAR(50) UNIQUE NOT NULL, value VARCHAR(255) NOT NULL);
            INSERT INTO settings VALUES (1, 'Mode', 'balanced');
            CREATE TABLE flows (
                id TEXT PRIMARY KEY, source_ip TEXT, destination_ip TEXT, protocol TEXT,
                bandwidth INTEGER, flow_duration INTEGER, priority INTEGER, app_id TEXT, device_id TEXT
            );
            INSERT INTO flows VALUES ('legacy-f1', 'Unknown', 'Unknown', 'IPv4', 12345, 99, 5, 'org.onosproject.core', 'of:0000000000000001');
            CREATE TABLE events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, event TEXT NOT NULL,
                score INTEGER NOT NULL, source_ip TEXT NOT NULL, destination_ip TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO events (source, event, score, source_ip, destination_ip, timestamp)
            VALUES ('Netflow', 'Port Scanning', 75, '10.0.0.2', '10.0.0.1', '2025-01-13 01:24:13');
            CREATE TABLE actions (
                action_id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                action_type TEXT NOT NULL, reason TEXT NOT NULL, source_ip TEXT NOT NULL, admin_or_automated TEXT NOT NULL
            );
            INSERT INTO actions (timestamp, action_type, reason, source_ip, admin_or_automated)
            VALUES ('2025-01-13 01:25:00', 'Block [DRY_RUN]', 'Legacy audit', '10.0.0.2', 'Admin');
            """
        )
        con.commit()
        con.close()

        # Run idempotent migration twice
        database.init_db(str(legacy_db))
        database.init_db(str(legacy_db))

        self.assertGreaterEqual(database.get_schema_version(str(legacy_db)), 2)
        flows = database.get_flows(db_path_override=str(legacy_db))
        self.assertEqual(len(flows), 1)
        self.assertEqual(flows[0]["id"], "legacy-f1")
        self.assertIsNone(flows[0]["source_ip"])  # 'Unknown' never treated as IP
        self.assertEqual(flows[0]["bytes"], 12345)
        self.assertEqual(flows[0]["duration_seconds"], 99)
        self.assertEqual(flows[0]["state"], "UNKNOWN")  # Never fabricated ACTIVE
        self.assertEqual(flows[0]["lifecycle_state"], "HISTORICAL")

        # Backup & restore verification
        bak_path = Path(self._tmpdir.name) / "legacy_backup.db"
        bak_info = database.backup_database(bak_path, db_path_override=str(legacy_db))
        self.assertEqual(bak_info["integrity"], "ok")
        self.assertTrue(len(bak_info["sha256"]) == 64)

        restored_path = Path(self._tmpdir.name) / "restored.db"
        rest_info = database.restore_database(bak_path, db_path_override=str(restored_path))
        self.assertEqual(rest_info["integrity"], "ok")
        self.assertEqual(len(database.get_flows(db_path_override=str(restored_path))), 1)
        self.assertEqual(len(database.get_actions(db_path_override=str(restored_path))), 1)

    def test_unified_sqlite_repository_uses_same_canonical_schema(self):
        repo = SQLiteRepository(self.db_path)
        repo.init_schema()
        repo.store_flows([{"id": "repo-flow-1", "device_id": "of:0000000000000001", "table_id": 0, "bytes": 500, "packets": 5, "state": "ADDED"}])
        via_db = database.get_flows()
        self.assertEqual(len(via_db), 1)
        self.assertEqual(via_db[0]["id"], "repo-flow-1")
        self.assertEqual(via_db[0]["bytes"], 500)
        self.assertEqual(via_db[0]["packets"], 5)

    def test_upsert_reconciliation_counter_reset_and_out_of_order_protection(self):
        raw_flow_1 = {
            "id": "f-100", "deviceId": "of:0000000000000001", "tableId": 0, "priority": 40000,
            "appId": "org.onosproject.core", "state": "ADDED", "bytes": 1000, "packets": 10, "life": 20,
            "selector": {"criteria": [{"type": "ETH_TYPE", "ethType": "0x0800"}, {"type": "IPV4_SRC", "ip": "10.0.0.2/32"}]},
            "treatment": {"instructions": [{"type": "OUTPUT", "port": "CONTROLLER"}]},
        }
        raw_flow_2 = {
            "id": "f-200", "deviceId": "of:0000000000000002", "tableId": 0, "priority": 10,
            "appId": "org.onosproject.fwd", "state": "ADDED", "bytes": 400, "packets": 4, "life": 5,
            "selector": {"criteria": [{"type": "ETH_TYPE", "ethType": "0x0806"}]},
            "treatment": {"instructions": [{"type": "OUTPUT", "port": "2"}]},
        }
        p1, p2 = parse_onos_flow(raw_flow_1), parse_onos_flow(raw_flow_2)

        # Snapshot 1: insert both
        s1 = database.sync_flows_snapshot([p1, p2], observed_at_utc="2026-12-14T10:00:00Z", reconcile_missing=True)
        self.assertEqual(s1["inserted"], 2)

        # Snapshot 2: f-100 counter reset (bytes 1000 -> 200), f-200 disappeared from ONOS -> marked REMOVED, never deleted!
        p1_reset = dict(p1, bytes=200, packets=2, duration_seconds=2)
        s2 = database.sync_flows_snapshot([p1_reset], observed_at_utc="2026-12-14T10:00:10Z", reconcile_missing=True)
        self.assertEqual(s2["updated"], 1)
        self.assertEqual(s2["marked_removed"], 1)
        self.assertEqual(s2["counter_resets"], 1)

        # Snapshot 3: out-of-order older timestamp must NOT overwrite newer snapshot
        p1_old = dict(p1, bytes=999999, packets=999)
        s3 = database.sync_flows_snapshot([p1_old], observed_at_utc="2026-12-14T10:00:05Z", reconcile_missing=False)
        self.assertEqual(s3["skipped_out_of_order"], 1)

        res = database.query_flows(page=1, page_size=10)
        self.assertEqual(res["counts"]["total"], 2)
        self.assertEqual(res["counts"]["active"], 1)
        self.assertEqual(res["counts"]["removed"], 1)
        by_id = {f["id"]: f for f in res["data"]}
        self.assertEqual(by_id["f-100"]["bytes"], 200)
        self.assertEqual(by_id["f-100"]["counter_reset_count"], 1)
        self.assertEqual(by_id["f-100"]["first_seen_utc"], "2026-12-14T10:00:00Z")
        self.assertEqual(by_id["f-100"]["last_seen_utc"], "2026-12-14T10:00:10Z")
        self.assertEqual(by_id["f-200"]["lifecycle_state"], "REMOVED")
        self.assertEqual(by_id["f-200"]["removed_at_utc"], "2026-12-14T10:00:10Z")

    def test_delete_flow_history_tombstone_prevents_replay_and_preserves_audit_and_onos(self):
        delete_epoch = datetime.now(timezone.utc).replace(microsecond=0)
        initial_observed_at = (delete_epoch - timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
        replay_observed_at = (delete_epoch + timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
        new_incarnation_observed_at = (delete_epoch + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        flow = {
            "id": "f-del-1", "device_id": "of:0000000000000001", "table_id": 0,
            "bytes": 512, "packets": 8, "duration_seconds": 60, "state": "ADDED",
        }
        database.sync_flows_snapshot([flow], observed_at_utc=initial_observed_at)
        fkey = database.build_flow_key("of:0000000000000001", 0, "f-del-1")

        # Require confirm=true and API key when configured
        with patch.dict(os.environ, {"SDNFLOW_API_KEY": "secret-admin-key"}):
            unauth = self.client.post("/api/flows/delete", json={"confirm": True, "flow_keys": [fkey]})
            self.assertEqual(unauth.status_code, 401)

            no_confirm = self.client.post(
                "/api/flows/delete",
                json={"confirm": False, "flow_keys": [fkey]},
                headers={"X-SDNFlow-API-Key": "secret-admin-key"},
            )
            self.assertEqual(no_confirm.status_code, 400)

            preview = self.client.post("/api/flows/retention-preview", json={"flow_keys": [fkey]})
            self.assertEqual(preview.status_code, 200)
            self.assertEqual(preview.get_json()["matched_count"], 1)
            self.assertFalse(preview.get_json()["live_onos_affected"])

            with patch("requests.delete") as mock_onos_del:
                deleted = self.client.post(
                    "/api/flows/delete",
                    json={"confirm": True, "flow_keys": [fkey], "reason": "Retention test"},
                    headers={"X-SDNFlow-API-Key": "secret-admin-key"},
                )
                self.assertEqual(deleted.status_code, 200)
                body = deleted.get_json()
                self.assertEqual(body["deleted_count"], 1)
                self.assertFalse(body["live_onos_affected"])
                self.assertFalse(body["audit_logs_affected"])
                # Must NEVER call ONOS DELETE
                mock_onos_del.assert_not_called()

        # Audit record persisted in actions
        actions = database.get_actions()
        self.assertTrue(any("Flow History Delete" in a["action_type"] for a in actions))

        # Replaying same unchanged flow (duration >= 60) must be suppressed by tombstone
        replay = database.sync_flows_snapshot(
            [dict(flow, duration_seconds=70)],
            observed_at_utc=replay_observed_at,
        )
        self.assertEqual(replay["skipped_tombstoned"], 1)
        self.assertEqual(len(database.get_flows()), 0)

        # Genuinely new incarnation (duration restarted < 60 after delete timestamp) IS accepted
        new_inc = database.sync_flows_snapshot(
            [dict(flow, duration_seconds=5)],
            observed_at_utc=new_incarnation_observed_at,
        )
        self.assertEqual(new_inc["inserted"], 1)

    def test_outage_marks_sync_offline_without_wiping_history(self):
        database.sync_flows_snapshot(
            [{"id": "keep-me", "device_id": "of:0000000000000001", "table_id": 0, "bytes": 100, "state": "ADDED"}],
            observed_at_utc="2026-12-14T10:00:00Z",
        )
        database.mark_flow_sync_error("ONOS connection refused")
        res = database.query_flows()
        self.assertEqual(res["sync_status"], "OFFLINE")
        self.assertEqual(res["counts"]["total"], 1)

    def test_query_elastic_never_fabricates_source_ip_from_queried_ip(self):
        unattributed_doc = {
            "@timestamp": "2026-12-14T09:00:00Z",
            "event_type": "sdn_port_traffic",
            "switch_id": "of:0000000000000001",
            "port_number": "5",
            "rx_pps": 25.0,
        }
        norm = query_elastic._normalize_sdn_doc(unattributed_doc, queried_ip="10.0.0.2")
        self.assertIsNone(norm["source"]["ip"])
        self.assertIsNone(norm["client"]["ip"])
        self.assertEqual(norm["attribution_status"], "TOPOLOGY_CORRELATED_AT_QUERY_TIME")
        self.assertEqual(norm["queried_ip"], "10.0.0.2")

        # Multi-host port must be marked AMBIGUOUS, not attributed to [0]
        multi_doc = dict(unattributed_doc, host_ips=["10.0.0.2", "10.0.0.9"])
        norm_multi = query_elastic._normalize_sdn_doc(multi_doc, queried_ip="10.0.0.2")
        self.assertIsNone(norm_multi["source"]["ip"])
        self.assertEqual(norm_multi["attribution_status"], "AMBIGUOUS_MULTI_HOST_PORT")

    def test_port_only_alert_never_auto_blocks_even_in_active_enforcement(self):
        port_alert = {
            "alert_key": "port-only-alert-1",
            "switch_id": "of:0000000000000001",
            "port_number": "5",
            "rx_pps": 90.0,
            "tx_pps": 1.0,
            "peak_pps": 90.0,
            "threshold_pps": 15.0,
            "consecutive_samples": 2,
            "detected_at_utc": "2026-12-14T10:00:00Z",
            "test_only": False,
            # No packet_evidence_corroborated / utc_correlation_verified
        }
        with patch.dict(os.environ, {"SDNFLOW_DEFENSE_MODE": "ACTIVE_ENFORCEMENT"}), \
             patch("run._correlate_alert_host", return_value=("10.0.0.2", "00:00:00:00:00:02")), \
             patch("run.block_ip") as mock_block:
            inserted = _store_detector_alert(port_alert)
            self.assertTrue(inserted)
            mock_block.assert_not_called()

        anomalies = database.get_anomalies()
        self.assertEqual(anomalies[0]["verification_status"], "SUSPECTED_PORT_ANOMALY")

    def test_unauthenticated_manual_block_rejected_in_active_enforcement(self):
        verdict = evaluate_safety_gate(
            action_type="block_ip",
            defense_mode=DefenseMode.ACTIVE_ENFORCEMENT.value,
            target_ip="10.0.0.2",
            manual_operator_override=True,
            operator_approved=True,
            operator_authenticated=False,
            explicit_dry_run=False,
        )
        self.assertFalse(verdict.allowed_to_execute)
        self.assertFalse(verdict.safety_checks["evidence_attribution_satisfied"])
        self.assertFalse(verdict.safety_checks["operator_approval_satisfied"])

        with patch.dict(os.environ, {"SDNFLOW_DEFENSE_MODE": "ACTIVE_ENFORCEMENT", "SDNFLOW_API_KEY": ""}):
            res = self.client.post("/api/block", json={"srcIp": "10.0.0.2", "dry_run": False})
            self.assertEqual(res.status_code, 403)
            self.assertEqual(res.get_json()["status"], "APPROVAL_REQUIRED")

    def test_mutating_admin_endpoints_fail_closed_when_api_key_unconfigured(self):
        with patch.dict(os.environ, {"SDNFLOW_API_KEY": ""}):
            self.assertEqual(
                self.client.post("/api/save-settings", json={"Mode": "strict"}).status_code,
                403,
            )
            self.assertEqual(
                self.client.post("/api/ignore", json={"srcIp": "10.0.0.2"}).status_code,
                403,
            )
            self.assertEqual(
                self.client.post("/api/save-flows").status_code,
                403,
            )
            self.assertEqual(
                self.client.post("/api/flows/delete", json={"confirm": True, "flow_keys": ["k1"]}).status_code,
                403,
            )
            self.assertEqual(
                self.client.post("/api/unblock", json={"srcIp": "10.0.0.2", "dry_run": False}).status_code,
                403,
            )

    def test_blast_radius_broad_cidr_rejected_by_safety_gate(self):
        verdict = evaluate_safety_gate(
            action_type="block_ip",
            defense_mode=DefenseMode.ACTIVE_ENFORCEMENT.value,
            target_ip="10.20.0.0/16",
            manual_operator_override=True,
            operator_approved=True,
            operator_authenticated=True,
            explicit_dry_run=False,
        )
        self.assertFalse(verdict.safety_checks["valid_and_unprotected_target"])
        self.assertFalse(verdict.allowed_to_execute)
        self.assertTrue(any("Blast-radius" in r for r in verdict.rejection_reasons))

    def test_client_forged_operator_and_role_fields_ignored_server_side(self):
        flow = {"id": "f-ident-1", "device_id": "of:0000000000000001", "table_id": 0, "bytes": 100, "state": "ADDED"}
        database.sync_flows_snapshot([flow], observed_at_utc="2026-12-14T10:00:00Z")
        fkey = database.build_flow_key("of:0000000000000001", 0, "f-ident-1")

        with patch.dict(os.environ, {"SDNFLOW_API_KEY": "valid-op-key"}):
            res = self.client.post(
                "/api/flows/delete",
                json={"confirm": True, "flow_keys": [fkey], "operator": "SpoofedSuperAdmin"},
                headers={"X-SDNFlow-API-Key": "valid-op-key"},
            )
            self.assertEqual(res.status_code, 200)
        actions = database.get_actions()
        del_action = next(a for a in actions if "Flow History Delete" in a["action_type"])
        self.assertEqual(del_action["admin_or_automated"], "AuthenticatedOperator")
        self.assertNotEqual(del_action["admin_or_automated"], "SpoofedSuperAdmin")

    def test_collector_buffer_overflow_tracks_dropped_events_and_degraded_state(self):
        from collections import deque
        from collectors import onos_port_elk_collector as col

        buf = deque(maxlen=200)
        status = {
            "state": "HEALTHY",
            "dropped_events_total": 0,
            "buffered_events": 0,
            "buffer_capacity": 200,
            "buffer_utilization_pct": 0.0,
        }
        drops = 0
        for i in range(250):
            if col.enqueue_buffered_event(buf, {"event_id": f"e-{i}"}, status):
                drops += 1

        self.assertEqual(drops, 50)
        self.assertEqual(status["dropped_events_total"], 50)
        self.assertEqual(status["buffered_events"], 200)
        self.assertEqual(status["buffer_utilization_pct"], 100.0)
        self.assertEqual(status["state"], "DEGRADED")
        self.assertEqual(buf[0]["event_id"], "e-50")
        self.assertEqual(buf[-1]["event_id"], "e-249")

        res = self.client.get("/api/collector-status")
        self.assertEqual(res.status_code, 200)
        self.assertIn("dropped_events_total", res.get_json()["data"])
        self.assertIn("buffer_utilization_pct", res.get_json()["data"])

    def test_delete_flow_history_removes_legacy_rows_with_null_id(self):
        """Deleting a stored flow row whose nullable TEXT id is NULL must remove it via rowid."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(
                """
                INSERT INTO flows (
                    id, flow_key, device_id, app_id, state, lifecycle_state,
                    source_ip, destination_ip, first_seen_utc, last_seen_utc
                ) VALUES (NULL, ?, 'of:0000000000000006', 'legacy.app', 'REMOVED', 'REMOVED',
                          '10.0.0.99/32', '10.0.0.1/32', '2026-12-14T10:00:00Z', '2026-12-14T10:00:00Z')
                """,
                ("of:0000000000000006|null-id-legacy-1",),
            )
            conn.commit()
        finally:
            conn.close()

        with patch.dict(os.environ, {"SDNFLOW_API_KEY": "test-operator-secret-key"}):
            res = self.client.post(
                "/api/flows/delete",
                json={"flow_keys": ["of:0000000000000006|null-id-legacy-1"], "confirm": True},
                headers={"X-SDNFlow-API-Key": "test-operator-secret-key"},
            )
        self.assertEqual(res.status_code, 200)
        payload = res.get_json()
        self.assertEqual(payload["deleted_count"], 1)

        after = self.client.get("/api/get-flows?search=10.0.0.99").get_json()
        self.assertEqual(after["data"], [])
        self.assertEqual(after["pagination"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
