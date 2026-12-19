"""Unified SQLite repository backed by the canonical app.database schema & WAL engine."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app import database as canonical_db
from sdnflowguard.infrastructure.configuration.settings import DEFAULT_DB_PATH


class SQLiteRepository:
    """Repository encapsulating unified SQLite operations on sdnflowguard.db."""

    def __init__(self, db_path: Path | str | None = None):
        self._db_path = Path(db_path) if db_path else DEFAULT_DB_PATH

    @property
    def db_path(self) -> Path:
        return self._db_path

    def connection(self):
        return canonical_db.get_connection(str(self._db_path))

    def init_schema(self) -> None:
        """Apply idempotent canonical schema & versioned migrations without data loss."""
        canonical_db.init_db(str(self._db_path))

    def store_action(
        self,
        action: str,
        details: str | dict[str, Any],
        source_ip: str = "N/A",
        admin_or_automated: str = "Admin",
    ) -> int:
        reason = details if isinstance(details, str) else str(details)
        return int(
            canonical_db.record_action(
                action_type=action,
                reason=reason,
                source_ip=source_ip,
                admin_or_automated=admin_or_automated,
                db_path_override=str(self._db_path),
            )
            or 0
        )

    def store_flows(self, flows: list[dict[str, Any]], reconcile_missing: bool = False) -> dict[str, Any]:
        return canonical_db.sync_flows_snapshot(
            flows,
            reconcile_missing=reconcile_missing,
            db_path_override=str(self._db_path),
        )

    def get_flows(self, limit: int = 50) -> list[dict[str, Any]]:
        return canonical_db.get_flows(limit=int(limit), db_path_override=str(self._db_path))

    def query_flows(self, **kwargs: Any) -> dict[str, Any]:
        return canonical_db.query_flows(db_path_override=str(self._db_path), **kwargs)

    def delete_flow_history(self, **kwargs: Any) -> dict[str, Any]:
        return canonical_db.delete_flow_history(db_path_override=str(self._db_path), **kwargs)

    def get_actions(self, limit: int = 100) -> list[dict[str, Any]]:
        return canonical_db.get_actions(limit=int(limit), db_path_override=str(self._db_path))

    def set_setting(self, key: str, value: Any) -> None:
        canonical_db.save_settings({str(key): str(value)}, db_path_override=str(self._db_path))

    def get_setting(self, key: str) -> str | None:
        return canonical_db.get_setting_value(str(key), db_path_override=str(self._db_path))

    def get_all_settings(self) -> dict[str, str]:
        return canonical_db.get_settings(db_path_override=str(self._db_path))

    def store_event(
        self,
        event_type: str,
        details: dict[str, Any],
        timestamp: str | None = None,
    ) -> bool:
        payload = {
            "Source": details.get("source") or details.get("Source") or "SDNFlowGuard",
            "Event": event_type,
            "Score": details.get("score") or details.get("Score") or 0,
            "SourceIP": details.get("source_ip") or details.get("SourceIP") or "0.0.0.0",
            "DestinationIP": details.get("destination_ip") or details.get("DestinationIP") or "0.0.0.0",
            "Timestamp": timestamp or details.get("timestamp") or canonical_db.utc_timestamp(),
            "alert_key": details.get("alert_key"),
            "test_only": bool(details.get("test_only", False)),
            "provenance": details.get("provenance"),
            "severity": details.get("severity") or "unknown",
        }
        return bool(canonical_db.save_event(payload, db_path_override=str(self._db_path)))

    def get_events(self, start_time: datetime, end_time: datetime) -> list[dict[str, Any]]:
        start_utc = canonical_db.utc_timestamp(start_time)
        end_utc = canonical_db.utc_timestamp(end_time)
        all_events = canonical_db.get_anomalies(db_path_override=str(self._db_path))
        return [
            evt for evt in all_events
            if evt.get("timestamp") and start_utc <= str(evt["timestamp"]) <= end_utc
        ]

    def get_recent_events(self, days: int = 2) -> list[dict[str, Any]]:
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(days=days)
        return self.get_events(start_time, end_time)
