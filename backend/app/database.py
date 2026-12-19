import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from datetime import datetime, timedelta, timezone

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = str(PROJECT_ROOT / "database" / "sdnflowguard.db")
SCHEMA_VERSION = 2

_ALLOWED_FLOW_SORT_COLUMNS = {
    "last_seen_utc": "COALESCE(last_seen_utc, first_seen_utc, '')",
    "first_seen_utc": "COALESCE(first_seen_utc, '')",
    "bytes": "COALESCE(bytes, bandwidth, 0)",
    "packets": "COALESCE(packets, 0)",
    "duration_seconds": "COALESCE(duration_seconds, flow_duration, 0)",
    "priority": "COALESCE(priority, 0)",
    "device_id": "COALESCE(device_id, '')",
    "state": "COALESCE(state, '')",
    "lifecycle_state": "COALESCE(lifecycle_state, '')",
}


def utc_timestamp(value=None):
    """Normalize audit timestamps to UTC ISO-8601 ending in 'Z'. Legacy SQLite timestamps are UTC."""
    if value is None:
        parsed = datetime.now(timezone.utc)
    else:
        try:
            raw = re.sub(r"(\.\d{6})\d+", r"\1", str(value).strip().replace("Z", "+00:00"))
            parsed = datetime.fromisoformat(raw)
        except (ValueError, TypeError):
            return value
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_utc_dt(value):
    if not value:
        return None
    try:
        raw = re.sub(r"(\.\d{6})\d+", r"\1", str(value).strip().replace("Z", "+00:00"))
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def _resolve_db_path() -> str:
    env_override = os.environ.get("SDNFLOW_DB_PATH")
    if env_override:
        return str(Path(env_override).resolve())
    return str(DB_PATH)


def build_flow_key(device_id, table_id, flow_id) -> str:
    dev = str(device_id or "unknown").strip() or "unknown"
    try:
        tbl = int(table_id if table_id is not None else 0)
    except (ValueError, TypeError):
        tbl = 0
    fid = str(flow_id or "").strip()
    return f"{dev}|{tbl}|{fid}"


@contextlib.contextmanager
def get_connection(db_path_override=None):
    """Managed SQLite connection context manager with WAL concurrency and explicit close."""
    target = Path(db_path_override or _resolve_db_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15)
    try:
        conn.execute("PRAGMA busy_timeout=15000;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
        except sqlite3.OperationalError:
            pass
        with conn:
            yield conn
    finally:
        conn.close()


def _ensure_columns(cursor, table_name, column_specs):
    existing = {row[1] for row in cursor.execute(f"PRAGMA table_info({table_name})").fetchall()}
    for col_name, col_def in column_specs:
        if col_name not in existing:
            cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")


def init_db(db_path_override=None):
    """Initialize and run idempotent versioned migrations on the canonical SQLite schema."""
    with get_connection(db_path_override) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at_utc TEXT NOT NULL
            );
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                setting_id INTEGER PRIMARY KEY AUTOINCREMENT,
                key VARCHAR(50) UNIQUE NOT NULL,
                value VARCHAR(255) NOT NULL
            );
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS flows (
                id TEXT PRIMARY KEY,
                source_ip TEXT,
                destination_ip TEXT,
                protocol TEXT,
                bandwidth INTEGER,
                flow_duration INTEGER,
                priority INTEGER,
                app_id TEXT,
                device_id TEXT
            );
            """
        )
        _ensure_columns(
            cursor,
            "flows",
            (
                ("flow_key", "TEXT"),
                ("table_id", "INTEGER DEFAULT 0"),
                ("table_name", "TEXT"),
                ("source_mac", "TEXT"),
                ("destination_mac", "TEXT"),
                ("in_port", "TEXT"),
                ("eth_type", "TEXT"),
                ("ip_proto", "INTEGER"),
                ("bytes", "INTEGER"),
                ("packets", "INTEGER"),
                ("duration_seconds", "INTEGER"),
                ("state", "TEXT"),
                ("lifecycle_state", "TEXT DEFAULT 'HISTORICAL'"),
                ("match_criteria", "TEXT"),
                ("selector_json", "TEXT"),
                ("treatment_json", "TEXT"),
                ("treatment_summary", "TEXT"),
                ("output_ports_json", "TEXT"),
                ("output_port", "TEXT"),
                ("has_ip_match", "INTEGER DEFAULT 0"),
                ("is_table_miss", "INTEGER DEFAULT 0"),
                ("first_seen_utc", "TEXT"),
                ("last_seen_utc", "TEXT"),
                ("removed_at_utc", "TEXT"),
                ("observation_count", "INTEGER DEFAULT 1"),
                ("provenance", "TEXT DEFAULT 'HISTORICAL'"),
                ("counter_reset_count", "INTEGER DEFAULT 0"),
            ),
        )
        # Non-destructive backfill of legacy flows rows (preserve every row; never fabricate ACTIVE state)
        cursor.execute(
            """
            UPDATE flows
            SET
                flow_key = COALESCE(NULLIF(flow_key, ''), COALESCE(device_id, 'unknown') || '|' || COALESCE(table_id, 0) || '|' || id),
                bytes = COALESCE(bytes, bandwidth),
                duration_seconds = COALESCE(duration_seconds, flow_duration),
                state = COALESCE(NULLIF(state, ''), 'UNKNOWN'),
                lifecycle_state = COALESCE(NULLIF(lifecycle_state, ''), 'HISTORICAL'),
                provenance = COALESCE(NULLIF(provenance, ''), 'HISTORICAL'),
                observation_count = COALESCE(observation_count, 1),
                counter_reset_count = COALESCE(counter_reset_count, 0)
            WHERE flow_key IS NULL OR flow_key = '' OR state IS NULL OR lifecycle_state IS NULL;
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS flow_tombstones (
                flow_key TEXT PRIMARY KEY,
                flow_id TEXT,
                device_id TEXT,
                deleted_at_utc TEXT NOT NULL,
                deleted_by TEXT NOT NULL,
                reason TEXT,
                last_seen_at_delete_utc TEXT,
                deleted_duration_seconds INTEGER,
                scope TEXT DEFAULT 'MANUAL_DELETE'
            );
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS sync_metadata (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at_utc TEXT NOT NULL
            );
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                event TEXT NOT NULL,
                score INTEGER NOT NULL,
                source_ip TEXT NOT NULL,
                destination_ip TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        _ensure_columns(
            cursor,
            "events",
            (
                ("alert_key", "TEXT"),
                ("test_only", "INTEGER DEFAULT 0"),
                ("provenance", "TEXT"),
                ("source_mac", "TEXT"),
                ("switch_id", "TEXT"),
                ("port_number", "TEXT"),
                ("sample_count", "INTEGER"),
                ("detected_at_utc", "TEXT"),
                ("severity", "TEXT"),
                ("correlation_id", "TEXT"),
                ("confidence", "REAL"),
                ("verification_status", "TEXT"),
            ),
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS actions (
                action_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                action_type TEXT NOT NULL,
                reason TEXT NOT NULL,
                source_ip TEXT NOT NULL,
                admin_or_automated TEXT NOT NULL
            );
            """
        )
        # Indexes for pagination, filtering, deduplication, and audit sorting
        cursor.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_events_alert_key "
            "ON events(alert_key) WHERE alert_key IS NOT NULL"
        )
        cursor.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_flows_flow_key "
            "ON flows(flow_key) WHERE flow_key IS NOT NULL"
        )
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_flows_last_seen ON flows(last_seen_utc DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_flows_device_lifecycle ON flows(device_id, lifecycle_state, state)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_flows_app_id ON flows(app_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(timestamp DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_actions_timestamp ON actions(timestamp DESC)")

        now_utc = utc_timestamp()
        cursor.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, name, applied_at_utc) VALUES (?, ?, ?)",
            (1, "initial_canonical_tables", now_utc),
        )
        cursor.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, name, applied_at_utc) VALUES (?, ?, ?)",
            (2, "unified_stored_flows_tombstones_wal", now_utc),
        )
        conn.commit()


def get_schema_version(db_path_override=None) -> int:
    with get_connection(db_path_override) as conn:
        row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
        return int(row[0] if row else 0)


def _set_sync_meta(cursor, key, value, updated_at_utc=None):
    cursor.execute(
        """
        INSERT INTO sync_metadata (key, value, updated_at_utc)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at_utc=excluded.updated_at_utc;
        """,
        (str(key), "" if value is None else str(value), updated_at_utc or utc_timestamp()),
    )


def get_sync_metadata(db_path_override=None) -> dict:
    try:
        with get_connection(db_path_override) as conn:
            rows = conn.execute("SELECT key, value, updated_at_utc FROM sync_metadata").fetchall()
            return {r[0]: {"value": r[1], "updated_at_utc": r[2]} for r in rows}
    except sqlite3.Error:
        return {}


def mark_flow_sync_error(error_message, db_path_override=None):
    """Record ONOS flow sync outage without erasing persisted flow history."""
    now_utc = utc_timestamp()
    with get_connection(db_path_override) as conn:
        cur = conn.cursor()
        _set_sync_meta(cur, "flows_sync_status", "OFFLINE", now_utc)
        _set_sync_meta(cur, "flows_sync_error", str(error_message)[:500], now_utc)
        conn.commit()


def delete_event_entry(source_ip, db_path_override=None):
    try:
        with get_connection(db_path_override) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM events WHERE source_ip = ?", (source_ip,))
            conn.commit()
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def record_action(action_type, reason, source_ip, admin_or_automated, db_path_override=None):
    """Record an action taken to the actions table."""
    try:
        with get_connection(db_path_override) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO actions (action_type, reason, source_ip, admin_or_automated, timestamp)
                VALUES (?, ?, ?, ?, ?);
                """,
                (
                    str(action_type),
                    str(reason),
                    str(source_ip or "N/A"),
                    str(admin_or_automated or "Admin"),
                    utc_timestamp(),
                ),
            )
            conn.commit()
            return cursor.lastrowid
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def get_actions(limit=None, db_path_override=None):
    """Retrieve actions from the actions table ordered newest first."""
    try:
        with get_connection(db_path_override) as conn:
            cursor = conn.cursor()
            sql = """
                SELECT timestamp, action_type, reason, source_ip, admin_or_automated, action_id
                FROM actions
                ORDER BY julianday(timestamp) DESC, action_id DESC
            """
            params = []
            if limit is not None:
                sql += " LIMIT ?"
                params.append(int(limit))
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            return [
                {
                    "action_id": row[5],
                    "timestamp": utc_timestamp(row[0]),
                    "action_type": row[1],
                    "reason": row[2],
                    "source_ip": row[3],
                    "admin_or_automated": row[4],
                }
                for row in rows
            ]
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def save_event(data, db_path_override=None):
    """Save an anomaly/security event to SQLite with idempotent alert_key deduplication."""
    try:
        event_stamp = utc_timestamp(data.get("Timestamp") or data.get("detected_at_utc"))
        provenance = str(data.get("provenance") or "").upper()
        if provenance not in ("LIVE", "HISTORICAL", "SAMPLE", "TEST"):
            source_name = str(data.get("Source") or data.get("source") or "").lower()
            if data.get("test_only") or "test" in source_name or "fixture" in source_name:
                provenance = "TEST"
            elif "sample" in source_name:
                provenance = "SAMPLE"
            else:
                try:
                    event_time = datetime.fromisoformat(str(event_stamp).replace("Z", "+00:00"))
                    research_end_utc = datetime(2026, 11, 30, 16, 59, 59, 999999, tzinfo=timezone.utc)
                    provenance = "HISTORICAL" if event_time <= research_end_utc else "LIVE"
                except (TypeError, ValueError):
                    provenance = "LIVE"
        with get_connection(db_path_override) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR IGNORE INTO events (
                    source, event, score, source_ip, destination_ip, timestamp,
                    alert_key, test_only, provenance, source_mac, switch_id,
                    port_number, sample_count, detected_at_utc, severity,
                    correlation_id, confidence, verification_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    str(data.get("Source") or "Unknown"),
                    str(data.get("Event") or "Unknown"),
                    int(float(data.get("Score", 0))),
                    str(data.get("SourceIP") or "0.0.0.0"),
                    str(data.get("DestinationIP") or "0.0.0.0"),
                    event_stamp,
                    data.get("alert_key"),
                    int(bool(data.get("test_only", False))),
                    provenance,
                    str(data.get("source_mac") or "N/A"),
                    str(data.get("switch_id") or "N/A"),
                    str(data.get("port_number") or "N/A"),
                    int(data.get("sample_count") or data.get("consecutive_samples") or 0),
                    utc_timestamp(data.get("detected_at_utc")) if data.get("detected_at_utc") else None,
                    str(data.get("severity") or "unknown"),
                    data.get("correlation_id") or data.get("alert_key"),
                    float(data["confidence"]) if data.get("confidence") is not None else None,
                    str(data.get("verification_status") or ("TEST_ONLY" if data.get("test_only") else "SUSPECTED")),
                ),
            )
            conn.commit()
            return cursor.rowcount > 0
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def get_anomalies(db_path_override=None):
    """Retrieve recent anomalies from the events table."""
    try:
        with get_connection(db_path_override) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT timestamp, source_ip, event, score, source, destination_ip,
                       test_only, provenance, source_mac, switch_id, port_number,
                       sample_count, detected_at_utc, severity, alert_key,
                       correlation_id, confidence, verification_status
                FROM events
                ORDER BY julianday(timestamp) DESC, event_id DESC;
                """
            )
            rows = cursor.fetchall()
            result = []
            for row in rows:
                stamp = utc_timestamp(row[0])
                provenance = row[7]
                if not provenance:
                    provenance = "TEST" if row[6] else "HISTORICAL"
                result.append({
                    "timestamp": stamp,
                    "source_ip": row[1],
                    "event": row[2],
                    "score": row[3],
                    "source": row[4] if len(row) > 4 else "Unknown",
                    "destination_ip": row[5] or "0.0.0.0",
                    "test_only": bool(row[6]),
                    "provenance": provenance,
                    "source_mac": row[8] or "N/A",
                    "switch_id": row[9] or "N/A",
                    "port_number": row[10] or "N/A",
                    "sample_count": row[11] or 0,
                    "detected_at_utc": row[12],
                    "severity": row[13] or "unknown",
                    "alert_key": row[14],
                    "correlation_id": row[15] or row[14],
                    "confidence": row[16],
                    "verification_status": row[17] or ("TEST_ONLY" if row[6] else "SUSPECTED"),
                })
            return result
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def save_settings(settings, db_path_override=None):
    """Save or update settings in the database."""
    try:
        with get_connection(db_path_override) as conn:
            cursor = conn.cursor()
            for key, value in settings.items():
                cursor.execute(
                    """
                    INSERT INTO settings (key, value)
                    VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value=excluded.value;
                    """,
                    (str(key), str(value)),
                )
            conn.commit()
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def get_settings(db_path_override=None):
    """Retrieve all settings as a dictionary from the database."""
    try:
        with get_connection(db_path_override) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT key, value FROM settings;")
            rows = cursor.fetchall()
            return {key: value for key, value in rows}
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def get_setting_value(key, db_path_override=None):
    """Retrieve a specific setting value by key from the database."""
    try:
        with get_connection(db_path_override) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM settings WHERE key = ?;", (str(key),))
            row = cursor.fetchone()
            return row[0] if row else None
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def _clean_nullable_str(val):
    if val is None:
        return None
    text = str(val).strip()
    if not text or text.lower() in ("unknown", "none", "null"):
        return None
    return text


def _normalize_incoming_flow(flow):
    flow_id = str(flow.get("id") or "").strip()
    device_id = _clean_nullable_str(flow.get("device_id") or flow.get("deviceId")) or "unknown"
    try:
        table_id = int(flow.get("table_id") if flow.get("table_id") is not None else flow.get("tableId", 0) or 0)
    except (ValueError, TypeError):
        table_id = 0
    flow_key = str(flow.get("flow_key") or build_flow_key(device_id, table_id, flow_id))

    bytes_raw = flow.get("bytes")
    if bytes_raw is None:
        bytes_raw = flow.get("byteCount")
    if bytes_raw is None:
        bytes_raw = flow.get("bandwidth")
    bytes_val = int(bytes_raw) if bytes_raw is not None else None

    packets_raw = flow.get("packets")
    if packets_raw is None:
        packets_raw = flow.get("packetCount")
    packets_val = int(packets_raw) if packets_raw is not None else None

    duration_raw = flow.get("duration_seconds")
    if duration_raw is None:
        duration_raw = flow.get("life_seconds")
    if duration_raw is None:
        duration_raw = flow.get("flow_duration")
    if duration_raw is None:
        duration_raw = flow.get("life")
    duration_val = int(duration_raw) if duration_raw is not None else None

    priority_raw = flow.get("priority")
    priority_val = int(priority_raw) if priority_raw is not None else 0

    output_ports = flow.get("output_ports")
    if isinstance(output_ports, str):
        try:
            output_ports = json.loads(output_ports)
        except ValueError:
            output_ports = [p.strip() for p in output_ports.split(",") if p.strip()]
    elif not isinstance(output_ports, list):
        out_single = _clean_nullable_str(flow.get("output_port") or flow.get("out_port"))
        output_ports = [out_single] if out_single else []

    treatment_summary = _clean_nullable_str(flow.get("treatment_summary"))
    output_port = _clean_nullable_str(flow.get("output_port")) or (
        ", ".join(str(p) for p in output_ports) if output_ports else treatment_summary
    )

    selector_raw = flow.get("selector_raw") if flow.get("selector_raw") is not None else flow.get("selector")
    treatment_raw = flow.get("treatment_raw") if flow.get("treatment_raw") is not None else flow.get("treatment")

    selector_json = (
        selector_raw if isinstance(selector_raw, str)
        else json.dumps(selector_raw, ensure_ascii=False) if selector_raw is not None
        else None
    )
    treatment_json = (
        treatment_raw if isinstance(treatment_raw, str)
        else json.dumps(treatment_raw, ensure_ascii=False) if treatment_raw is not None
        else None
    )

    source_ip = _clean_nullable_str(flow.get("source_ip"))
    destination_ip = _clean_nullable_str(flow.get("destination_ip"))
    state_val = _clean_nullable_str(flow.get("state")) or "UNKNOWN"

    return {
        "id": flow_id,
        "flow_key": flow_key,
        "device_id": device_id,
        "table_id": table_id,
        "table_name": str(flow.get("table_name") or table_id),
        "source_ip": source_ip,
        "destination_ip": destination_ip,
        "source_mac": _clean_nullable_str(flow.get("source_mac")),
        "destination_mac": _clean_nullable_str(flow.get("destination_mac")),
        "protocol": _clean_nullable_str(flow.get("protocol")),
        "eth_type": _clean_nullable_str(flow.get("eth_type")),
        "ip_proto": int(flow["ip_proto"]) if flow.get("ip_proto") not in (None, "") else None,
        "in_port": str(flow["in_port"]) if flow.get("in_port") not in (None, "") else None,
        "bytes": bytes_val,
        "bandwidth": bytes_val if bytes_val is not None else 0,
        "packets": packets_val,
        "duration_seconds": duration_val,
        "flow_duration": duration_val if duration_val is not None else 0,
        "priority": priority_val,
        "app_id": _clean_nullable_str(flow.get("app_id") or flow.get("appId")),
        "state": state_val,
        "match_criteria": _clean_nullable_str(flow.get("match_criteria")),
        "selector_json": selector_json,
        "treatment_json": treatment_json,
        "treatment_summary": treatment_summary,
        "output_ports_json": json.dumps(output_ports, ensure_ascii=False),
        "output_port": output_port,
        "has_ip_match": int(bool(flow.get("has_ip_match") or source_ip or destination_ip)),
        "is_table_miss": int(bool(flow.get("is_table_miss", False))),
        "provenance": str(flow.get("provenance") or "LIVE").upper(),
    }


def sync_flows_snapshot(
    flows,
    observed_at_utc=None,
    source="ONOS",
    reconcile_missing=True,
    db_path_override=None,
):
    """Transactionally upsert ONOS flow observations without deleting historical rows.

    - Preserves `first_seen_utc`, increments `observation_count`, tracks `counter_reset_count`.
    - Respects `flow_tombstones` and `flows_retention_watermark_utc` to prevent replaying deleted history.
    - Rejects out-of-order stale updates (`observed_at_utc < existing.last_seen_utc`).
    - Reconciles absent previously ACTIVE flows to `lifecycle_state='REMOVED'` instead of deleting them.
    """
    obs_ts = utc_timestamp(observed_at_utc)
    obs_dt = _parse_utc_dt(obs_ts)

    deduped = {}
    for raw in flows or []:
        if not isinstance(raw, dict) or not raw.get("id"):
            continue
        item = _normalize_incoming_flow(raw)
        deduped[item["flow_key"]] = item

    inserted = 0
    updated = 0
    removed = 0
    skipped_tombstoned = 0
    skipped_out_of_order = 0
    counter_resets = 0

    try:
        with get_connection(db_path_override) as conn:
            cur = conn.cursor()

            wm_row = cur.execute(
                "SELECT value FROM sync_metadata WHERE key = 'flows_retention_watermark_utc'"
            ).fetchone()
            watermark_dt = _parse_utc_dt(wm_row[0]) if (wm_row and wm_row[0]) else None

            tombstones = {
                r[0]: {"deleted_at_utc": r[1], "deleted_duration_seconds": r[2]}
                for r in cur.execute(
                    "SELECT flow_key, deleted_at_utc, deleted_duration_seconds FROM flow_tombstones"
                ).fetchall()
            }

            existing_by_key = {}
            existing_by_id = {}
            for row in cur.execute(
                """
                SELECT id, flow_key, bytes, packets, duration_seconds, first_seen_utc,
                       last_seen_utc, observation_count, counter_reset_count, lifecycle_state
                FROM flows
                """
            ).fetchall():
                rec = {
                    "id": row[0],
                    "flow_key": row[1] or row[0],
                    "bytes": row[2],
                    "packets": row[3],
                    "duration_seconds": row[4],
                    "first_seen_utc": row[5],
                    "last_seen_utc": row[6],
                    "observation_count": int(row[7] or 1),
                    "counter_reset_count": int(row[8] or 0),
                    "lifecycle_state": row[9],
                }
                existing_by_key[rec["flow_key"]] = rec
                existing_by_id[rec["id"]] = rec

            seen_keys = set()
            for fkey, item in deduped.items():
                # 1. Global retention watermark guard (blocks replaying purged time ranges)
                if watermark_dt is not None and obs_dt is not None and obs_dt <= watermark_dt:
                    skipped_tombstoned += 1
                    continue

                # 2. Per-flow tombstone guard
                tomb = tombstones.get(fkey)
                if tomb:
                    tomb_dt = _parse_utc_dt(tomb["deleted_at_utc"])
                    if tomb_dt is not None and obs_dt is not None and obs_dt <= tomb_dt:
                        skipped_tombstoned += 1
                        continue
                    del_dur = tomb["deleted_duration_seconds"]
                    if (
                        del_dur is not None
                        and item["duration_seconds"] is not None
                        and item["duration_seconds"] >= del_dur
                    ):
                        # Same unchanged ONOS rule incarnation after manual history deletion -> keep tombstoned
                        skipped_tombstoned += 1
                        continue
                    # New incarnation observed after deletion (duration restarted) -> clear tombstone
                    cur.execute("DELETE FROM flow_tombstones WHERE flow_key = ?", (fkey,))

                seen_keys.add(fkey)
                existing = existing_by_key.get(fkey) or existing_by_id.get(item["id"])

                if existing:
                    existing_last_dt = _parse_utc_dt(existing["last_seen_utc"])
                    if existing_last_dt is not None and obs_dt is not None and obs_dt < existing_last_dt:
                        skipped_out_of_order += 1
                        continue

                    reset_inc = 0
                    if (
                        existing["bytes"] is not None
                        and item["bytes"] is not None
                        and item["bytes"] < existing["bytes"]
                    ) or (
                        existing["packets"] is not None
                        and item["packets"] is not None
                        and item["packets"] < existing["packets"]
                    ):
                        reset_inc = 1
                        counter_resets += 1

                    first_seen = existing["first_seen_utc"] or obs_ts
                    obs_count = existing["observation_count"] + 1
                    resets_total = existing["counter_reset_count"] + reset_inc

                    cur.execute(
                        """
                        UPDATE flows SET
                            flow_key = ?,
                            device_id = ?,
                            table_id = ?,
                            table_name = ?,
                            source_ip = ?,
                            destination_ip = ?,
                            source_mac = ?,
                            destination_mac = ?,
                            protocol = ?,
                            eth_type = ?,
                            ip_proto = ?,
                            in_port = ?,
                            bytes = ?,
                            bandwidth = ?,
                            packets = ?,
                            duration_seconds = ?,
                            flow_duration = ?,
                            priority = ?,
                            app_id = ?,
                            state = ?,
                            lifecycle_state = 'ACTIVE',
                            match_criteria = ?,
                            selector_json = ?,
                            treatment_json = ?,
                            treatment_summary = ?,
                            output_ports_json = ?,
                            output_port = ?,
                            has_ip_match = ?,
                            is_table_miss = ?,
                            first_seen_utc = ?,
                            last_seen_utc = ?,
                            removed_at_utc = NULL,
                            observation_count = ?,
                            provenance = ?,
                            counter_reset_count = ?
                        WHERE id = ?
                        """,
                        (
                            fkey,
                            item["device_id"],
                            item["table_id"],
                            item["table_name"],
                            item["source_ip"],
                            item["destination_ip"],
                            item["source_mac"],
                            item["destination_mac"],
                            item["protocol"],
                            item["eth_type"],
                            item["ip_proto"],
                            item["in_port"],
                            item["bytes"],
                            item["bandwidth"],
                            item["packets"],
                            item["duration_seconds"],
                            item["flow_duration"],
                            item["priority"],
                            item["app_id"],
                            item["state"],
                            item["match_criteria"],
                            item["selector_json"],
                            item["treatment_json"],
                            item["treatment_summary"],
                            item["output_ports_json"],
                            item["output_port"],
                            item["has_ip_match"],
                            item["is_table_miss"],
                            first_seen,
                            obs_ts,
                            obs_count,
                            item["provenance"],
                            resets_total,
                            existing["id"],
                        ),
                    )
                    updated += 1
                else:
                    cur.execute(
                        """
                        INSERT INTO flows (
                            id, flow_key, device_id, table_id, table_name,
                            source_ip, destination_ip, source_mac, destination_mac,
                            protocol, eth_type, ip_proto, in_port,
                            bytes, bandwidth, packets, duration_seconds, flow_duration,
                            priority, app_id, state, lifecycle_state,
                            match_criteria, selector_json, treatment_json, treatment_summary,
                            output_ports_json, output_port, has_ip_match, is_table_miss,
                            first_seen_utc, last_seen_utc, removed_at_utc,
                            observation_count, provenance, counter_reset_count
                        ) VALUES (
                            ?, ?, ?, ?, ?,
                            ?, ?, ?, ?,
                            ?, ?, ?, ?,
                            ?, ?, ?, ?, ?,
                            ?, ?, ?, 'ACTIVE',
                            ?, ?, ?, ?,
                            ?, ?, ?, ?,
                            ?, ?, NULL,
                            1, ?, 0
                        )
                        """,
                        (
                            item["id"],
                            fkey,
                            item["device_id"],
                            item["table_id"],
                            item["table_name"],
                            item["source_ip"],
                            item["destination_ip"],
                            item["source_mac"],
                            item["destination_mac"],
                            item["protocol"],
                            item["eth_type"],
                            item["ip_proto"],
                            item["in_port"],
                            item["bytes"],
                            item["bandwidth"],
                            item["packets"],
                            item["duration_seconds"],
                            item["flow_duration"],
                            item["priority"],
                            item["app_id"],
                            item["state"],
                            item["match_criteria"],
                            item["selector_json"],
                            item["treatment_json"],
                            item["treatment_summary"],
                            item["output_ports_json"],
                            item["output_port"],
                            item["has_ip_match"],
                            item["is_table_miss"],
                            obs_ts,
                            obs_ts,
                            item["provenance"],
                        ),
                    )
                    inserted += 1

            # Reconcile previously ACTIVE flows missing from current authoritative ONOS snapshot
            if reconcile_missing:
                for fkey, existing in existing_by_key.items():
                    if existing["lifecycle_state"] == "ACTIVE" and fkey not in seen_keys:
                        cur.execute(
                            """
                            UPDATE flows
                            SET lifecycle_state = 'REMOVED',
                                removed_at_utc = COALESCE(removed_at_utc, ?)
                            WHERE id = ?
                            """,
                            (obs_ts, existing["id"]),
                        )
                        removed += 1

            _set_sync_meta(cur, "flows_last_synced_utc", obs_ts, obs_ts)
            _set_sync_meta(cur, "flows_sync_status", "HEALTHY", obs_ts)
            _set_sync_meta(cur, "flows_sync_error", "", obs_ts)
            _set_sync_meta(cur, "flows_last_source", source, obs_ts)
            conn.commit()

        return {
            "observed_at_utc": obs_ts,
            "source": source,
            "received": len(deduped),
            "inserted": inserted,
            "updated": updated,
            "marked_removed": removed,
            "skipped_tombstoned": skipped_tombstoned,
            "skipped_out_of_order": skipped_out_of_order,
            "counter_resets": counter_resets,
        }
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def save_flows(flows, observed_at_utc=None, reconcile_missing=False, db_path_override=None):
    """Non-destructive upsert wrapper replacing legacy DELETE FROM flows."""
    return sync_flows_snapshot(
        flows,
        observed_at_utc=observed_at_utc,
        source="MANUAL_OR_LEGACY_CALL",
        reconcile_missing=reconcile_missing,
        db_path_override=db_path_override,
    )


def _row_to_flow_dict(row):
    output_ports = []
    if row[20]:
        try:
            output_ports = json.loads(row[20])
        except ValueError:
            output_ports = []
    selector = None
    if row[17]:
        try:
            selector = json.loads(row[17])
        except ValueError:
            selector = row[17]
    treatment = None
    if row[18]:
        try:
            treatment = json.loads(row[18])
        except ValueError:
            treatment = row[18]

    bytes_val = row[12] if row[12] is not None else row[4]
    duration_val = row[14] if row[14] is not None else row[5]
    packets_val = row[13]
    state_val = _clean_nullable_str(row[15]) or "UNKNOWN"
    lifecycle = _clean_nullable_str(row[16]) or "HISTORICAL"

    return {
        "id": row[0],
        "flow_key": row[9] or build_flow_key(row[8], row[10], row[0]),
        "source_ip": _clean_nullable_str(row[1]),
        "destination_ip": _clean_nullable_str(row[2]),
        "protocol": _clean_nullable_str(row[3]),
        "bytes": int(bytes_val) if bytes_val is not None else None,
        # Deprecated alias kept only for backward compatibility with older charts (represents byte counter, NOT bps)
        "bandwidth": int(bytes_val) if bytes_val is not None else 0,
        "packets": int(packets_val) if packets_val is not None else None,
        "duration_seconds": int(duration_val) if duration_val is not None else None,
        "flow_duration": int(duration_val) if duration_val is not None else 0,
        "priority": row[6],
        "app_id": _clean_nullable_str(row[7]),
        "device_id": _clean_nullable_str(row[8]),
        "table_id": row[10] if row[10] is not None else 0,
        "table_name": row[11],
        "state": state_val,
        "lifecycle_state": lifecycle,
        "selector": selector,
        "treatment": treatment,
        "treatment_summary": _clean_nullable_str(row[19]),
        "output_ports": output_ports,
        "output_port": _clean_nullable_str(row[21]) or (", ".join(str(p) for p in output_ports) if output_ports else None),
        "match_criteria": _clean_nullable_str(row[22]),
        "source_mac": _clean_nullable_str(row[23]),
        "destination_mac": _clean_nullable_str(row[24]),
        "in_port": row[25],
        "eth_type": _clean_nullable_str(row[26]),
        "ip_proto": row[27],
        "has_ip_match": bool(row[28]),
        "is_table_miss": bool(row[29]),
        "first_seen_utc": utc_timestamp(row[30]) if row[30] else None,
        "last_seen_utc": utc_timestamp(row[31]) if row[31] else None,
        "removed_at_utc": utc_timestamp(row[32]) if row[32] else None,
        "observation_count": int(row[33] or 1),
        "provenance": _clean_nullable_str(row[34]) or "HISTORICAL",
        "counter_reset_count": int(row[35] or 0),
    }


_FLOW_SELECT_COLS = """
    id, source_ip, destination_ip, protocol, bandwidth, flow_duration,
    priority, app_id, device_id, flow_key, table_id, table_name,
    bytes, packets, duration_seconds, state, lifecycle_state,
    selector_json, treatment_json, treatment_summary, output_ports_json,
    output_port, match_criteria, source_mac, destination_mac,
    in_port, eth_type, ip_proto, has_ip_match, is_table_miss,
    first_seen_utc, last_seen_utc, removed_at_utc,
    observation_count, provenance, counter_reset_count
"""


def query_flows(
    page=1,
    page_size=50,
    device_id=None,
    state=None,
    lifecycle_state=None,
    app_id=None,
    search=None,
    sort_by="last_seen_utc",
    sort_dir="desc",
    stale_after_seconds=60,
    db_path_override=None,
):
    """Query Stored Flow History with pagination, filters, sorting, and staleness metadata."""
    page_num = max(1, int(page or 1))
    size_num = max(1, min(int(page_size or 50), 500))
    sort_expr = _ALLOWED_FLOW_SORT_COLUMNS.get(str(sort_by or "last_seen_utc"), _ALLOWED_FLOW_SORT_COLUMNS["last_seen_utc"])
    direction = "ASC" if str(sort_dir or "desc").lower() == "asc" else "DESC"

    where_clauses = []
    params = []

    if device_id and str(device_id).upper() != "ALL":
        where_clauses.append("device_id = ?")
        params.append(str(device_id).strip())
    if state and str(state).upper() != "ALL":
        where_clauses.append("UPPER(COALESCE(state, 'UNKNOWN')) = ?")
        params.append(str(state).strip().upper())
    if lifecycle_state and str(lifecycle_state).upper() != "ALL":
        where_clauses.append("UPPER(COALESCE(lifecycle_state, 'HISTORICAL')) = ?")
        params.append(str(lifecycle_state).strip().upper())
    if app_id and str(app_id).upper() != "ALL":
        where_clauses.append("app_id = ?")
        params.append(str(app_id).strip())
    if search and str(search).strip():
        like = f"%{str(search).strip()}%"
        where_clauses.append(
            "(id LIKE ? OR COALESCE(flow_key,'') LIKE ? OR COALESCE(source_ip,'') LIKE ? "
            "OR COALESCE(destination_ip,'') LIKE ? OR COALESCE(device_id,'') LIKE ? "
            "OR COALESCE(app_id,'') LIKE ? OR COALESCE(match_criteria,'') LIKE ?)"
        )
        params.extend([like] * 7)

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    try:
        with get_connection(db_path_override) as conn:
            cur = conn.cursor()
            total_filtered = int(cur.execute(f"SELECT COUNT(*) FROM flows {where_sql}", params).fetchone()[0])

            counts_rows = cur.execute(
                "SELECT UPPER(COALESCE(lifecycle_state, 'HISTORICAL')), COUNT(*) FROM flows GROUP BY 1"
            ).fetchall()
            counts_map = {r[0]: int(r[1]) for r in counts_rows}
            total_all = sum(counts_map.values())

            offset = (page_num - 1) * size_num
            rows = cur.execute(
                f"""
                SELECT {_FLOW_SELECT_COLS}
                FROM flows
                {where_sql}
                ORDER BY {sort_expr} {direction}, id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, size_num, offset],
            ).fetchall()

            meta_rows = cur.execute("SELECT key, value FROM sync_metadata").fetchall()
            meta = {r[0]: r[1] for r in meta_rows}

        last_synced = meta.get("flows_last_synced_utc") or None
        raw_status = meta.get("flows_sync_status") or ("NO_DATA" if total_all == 0 else "HISTORICAL_ONLY")
        last_error = meta.get("flows_sync_error") or None

        stale = False
        if not last_synced:
            stale = True
        else:
            last_dt = _parse_utc_dt(last_synced)
            if last_dt is None:
                stale = True
            else:
                age_s = (datetime.now(timezone.utc) - last_dt).total_seconds()
                if age_s > float(stale_after_seconds):
                    stale = True
                    if raw_status == "HEALTHY":
                        raw_status = "STALE"

        total_pages = max(1, (total_filtered + size_num - 1) // size_num) if total_filtered > 0 else 1
        return {
            "data": [_row_to_flow_dict(r) for r in rows],
            "pagination": {
                "page": page_num,
                "page_size": size_num,
                "total": total_filtered,
                "total_pages": total_pages,
            },
            "counts": {
                "total": total_all,
                "active": counts_map.get("ACTIVE", 0),
                "removed": counts_map.get("REMOVED", 0),
                "historical": counts_map.get("HISTORICAL", 0),
            },
            "sync_status": raw_status,
            "last_synced_utc": last_synced,
            "stale": stale,
            "last_error": last_error,
        }
    except sqlite3.Error as exc:
        raise Exception(f"Database error: {exc}") from exc


def get_flows(limit=None, db_path_override=None):
    """Retrieve stored flow snapshots ordered by most recently observed."""
    res = query_flows(page=1, page_size=int(limit) if limit else 500, db_path_override=db_path_override)
    return res["data"]


def _build_flow_delete_where(flow_keys=None, start_utc=None, end_utc=None, older_than_days=None, lifecycle_state=None):
    clauses = []
    params = []

    if flow_keys:
        clean_keys = [str(k).strip() for k in flow_keys if str(k).strip()]
        if clean_keys:
            placeholders = ",".join("?" for _ in clean_keys)
            clauses.append(f"(flow_key IN ({placeholders}) OR id IN ({placeholders}))")
            params.extend(clean_keys)
            params.extend(clean_keys)

    if older_than_days is not None:
        days = max(0, int(older_than_days))
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat().replace("+00:00", "Z")
        clauses.append("(last_seen_utc IS NULL OR last_seen_utc <= ?)")
        params.append(cutoff)

    if start_utc:
        s_norm = utc_timestamp(start_utc)
        clauses.append("(last_seen_utc IS NOT NULL AND last_seen_utc >= ?)")
        params.append(s_norm)

    if end_utc:
        e_norm = utc_timestamp(end_utc)
        clauses.append("(last_seen_utc IS NULL OR last_seen_utc <= ?)")
        params.append(e_norm)

    if lifecycle_state and str(lifecycle_state).upper() != "ALL":
        clauses.append("UPPER(COALESCE(lifecycle_state, 'HISTORICAL')) = ?")
        params.append(str(lifecycle_state).strip().upper())

    return clauses, params


def preview_flow_deletion(
    flow_keys=None,
    start_utc=None,
    end_utc=None,
    older_than_days=None,
    lifecycle_state=None,
    db_path_override=None,
):
    """Non-destructive retention/deletion preview showing exact matching stored flow records."""
    clauses, params = _build_flow_delete_where(
        flow_keys=flow_keys,
        start_utc=start_utc,
        end_utc=end_utc,
        older_than_days=older_than_days,
        lifecycle_state=lifecycle_state,
    )
    if not clauses:
        return {
            "matched_count": 0,
            "sample": [],
            "scope_valid": False,
            "live_onos_affected": False,
            "audit_logs_affected": False,
            "message": "Specify flow_keys, older_than_days, lifecycle_state, or a UTC time range.",
        }

    where_sql = f"WHERE {' AND '.join(clauses)}"
    with get_connection(db_path_override) as conn:
        cur = conn.cursor()
        count = int(cur.execute(f"SELECT COUNT(*) FROM flows {where_sql}", params).fetchone()[0])
        sample_rows = cur.execute(
            f"""
            SELECT flow_key, id, device_id, lifecycle_state, last_seen_utc, bytes
            FROM flows {where_sql}
            ORDER BY COALESCE(last_seen_utc, '') DESC LIMIT 10
            """,
            params,
        ).fetchall()

    return {
        "matched_count": count,
        "sample": [
            {
                "flow_key": r[0],
                "id": r[1],
                "device_id": r[2],
                "lifecycle_state": r[3],
                "last_seen_utc": r[4],
                "bytes": r[5],
            }
            for r in sample_rows
        ],
        "scope_valid": True,
        "live_onos_affected": False,
        "audit_logs_affected": False,
    }


def delete_flow_history(
    flow_keys=None,
    start_utc=None,
    end_utc=None,
    older_than_days=None,
    lifecycle_state=None,
    deleted_by="Admin",
    reason="Authorized flow history cleanup",
    db_path_override=None,
):
    """Atomically delete selected SQLite flow history, insert tombstones, and record audit trail.

    Never deletes live ONOS rules and never deletes rows from the `actions` audit table.
    """
    clauses, params = _build_flow_delete_where(
        flow_keys=flow_keys,
        start_utc=start_utc,
        end_utc=end_utc,
        older_than_days=older_than_days,
        lifecycle_state=lifecycle_state,
    )
    if not clauses:
        raise ValueError("Refusing unfiltered flow history deletion; provide explicit target keys or time range.")

    where_sql = f"WHERE {' AND '.join(clauses)}"
    now_utc = utc_timestamp()

    with get_connection(db_path_override) as conn:
        cur = conn.cursor()
        matched = cur.execute(
            f"""
            SELECT rowid, id, flow_key, device_id, last_seen_utc, duration_seconds
            FROM flows {where_sql}
            """,
            params,
        ).fetchall()

        deleted_keys = []
        scope_label = "FLOW_KEYS" if flow_keys else ("RETENTION_DAYS" if older_than_days is not None else "TIME_RANGE")
        for row in matched:
            row_id, fid, fkey, dev_id, last_seen, dur_sec = row
            canon_key = fkey or build_flow_key(dev_id, 0, fid or str(row_id))
            cur.execute("DELETE FROM flows WHERE rowid = ?", (row_id,))
            if cur.rowcount <= 0:
                continue
            deleted_keys.append(canon_key)
            cur.execute(
                """
                INSERT INTO flow_tombstones (
                    flow_key, flow_id, device_id, deleted_at_utc, deleted_by,
                    reason, last_seen_at_delete_utc, deleted_duration_seconds, scope
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(flow_key) DO UPDATE SET
                    deleted_at_utc=excluded.deleted_at_utc,
                    deleted_by=excluded.deleted_by,
                    reason=excluded.reason,
                    last_seen_at_delete_utc=excluded.last_seen_at_delete_utc,
                    deleted_duration_seconds=excluded.deleted_duration_seconds,
                    scope=excluded.scope;
                """,
                (canon_key, fid, dev_id, now_utc, str(deleted_by), str(reason), last_seen, dur_sec, scope_label),
            )

        # Set retention watermark when deleting by time range / retention age so old snapshots cannot replay
        if older_than_days is not None:
            cutoff = (datetime.now(timezone.utc) - timedelta(days=max(0, int(older_than_days)))).isoformat().replace("+00:00", "Z")
            _set_sync_meta(cur, "flows_retention_watermark_utc", cutoff, now_utc)
        elif end_utc and not flow_keys:
            _set_sync_meta(cur, "flows_retention_watermark_utc", utc_timestamp(end_utc), now_utc)

        audit_reason = (
            f"{reason}; scope={scope_label}; deleted_count={len(deleted_keys)}; "
            f"tombstones_recorded={len(deleted_keys)}; live_onos_affected=False"
        )
        cur.execute(
            """
            INSERT INTO actions (action_type, reason, source_ip, admin_or_automated, timestamp)
            VALUES (?, ?, ?, ?, ?);
            """,
            ("Flow History Delete [AUDIT_RECORDED]", audit_reason, "SQLite:flows", str(deleted_by or "Admin"), now_utc),
        )
        audit_id = int(cur.lastrowid or 0)
        conn.commit()

    return {
        "deleted_count": len(deleted_keys),
        "deleted_flow_keys": deleted_keys,
        "tombstones_recorded": len(deleted_keys),
        "audit_action_id": audit_id,
        "deleted_at_utc": now_utc,
        "live_onos_affected": False,
        "audit_logs_affected": False,
    }


def backup_database(dest_path, db_path_override=None):
    """Create a consistent online backup of SQLite and verify integrity + SHA-256."""
    src_path = Path(db_path_override or _resolve_db_path())
    dst = Path(dest_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(src_path), timeout=15) as src_conn:
        with sqlite3.connect(str(dst)) as dst_conn:
            src_conn.backup(dst_conn)
    with sqlite3.connect(str(dst)) as chk:
        integrity = chk.execute("PRAGMA integrity_check").fetchone()[0]
    sha256 = hashlib.sha256(dst.read_bytes()).hexdigest()
    return {"backup_path": str(dst), "integrity": integrity, "sha256": sha256, "size_bytes": dst.stat().st_size}


def restore_database(backup_path, db_path_override=None):
    """Restore SQLite database from a verified backup using Online Backup API."""
    src = Path(backup_path)
    if not src.is_file():
        raise FileNotFoundError(f"Backup file not found: {src}")
    with sqlite3.connect(str(src)) as chk:
        integrity = chk.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"Refusing restore from corrupt backup: {integrity}")
    target = Path(db_path_override or _resolve_db_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(src), timeout=15) as src_conn:
        with sqlite3.connect(str(target), timeout=15) as dst_conn:
            src_conn.backup(dst_conn)
    return {"restored_to": str(target), "integrity": "ok"}
