from datetime import datetime, timedelta, timezone
import os
import re
from typing import Dict, List, Optional, Tuple

try:
    from .database import get_actions, get_anomalies
except ImportError:
    from database import get_actions, get_anomalies


DEFAULT_TIMEZONE = "Asia/Ho_Chi_Minh (UTC+07:00)"
DEFAULT_TIME_RANGE = "last_30d"
try:
    from zoneinfo import ZoneInfo
    VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
except (ImportError, KeyError):
    VIETNAM_TZ = timezone(timedelta(hours=7), name="Asia/Ho_Chi_Minh")


def _get_current_vn_time() -> datetime:
    """Get current wall-clock time in project timezone Asia/Ho_Chi_Minh (UTC+07:00)."""
    return datetime.now(VIETNAM_TZ).replace(tzinfo=None)


def _parse_timestamp(ts_value: Optional[str]) -> datetime:
    """Convert stored UTC instants to Vietnam wall time for local report filters.

    SQLite CURRENT_TIMESTAMP historically generated naive UTC, never local time.
    Aware ISO timestamps keep their offset; conversion happens only here.
    """
    if isinstance(ts_value, datetime):
        parsed = ts_value
    else:
        raw = re.sub(r"(\.\d{6})\d+", r"\1", str(ts_value or "").strip().replace("Z", "+00:00"))
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            return datetime(1970, 1, 1)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(VIETNAM_TZ).replace(tzinfo=None)


def _parse_boundary(date_val: Optional[str], is_end: bool = False) -> Optional[datetime]:
    """Parse start or end date boundary strings with inclusive day coverage."""
    if not date_val:
        return None
    if isinstance(date_val, datetime):
        return date_val.astimezone(VIETNAM_TZ).replace(tzinfo=None) if date_val.tzinfo else date_val
    raw = str(date_val).strip()
    if not raw or raw.upper() in ("ALL", "ALL_TIME", "NONE"):
        return None
    # If YYYY-MM-DD
    if len(raw) == 10 and raw.count("-") == 2:
        try:
            dt = datetime.strptime(raw, "%Y-%m-%d")
            if is_end:
                return dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            return dt.replace(hour=0, minute=0, second=0, microsecond=0)
        except ValueError:
            pass
    # If YYYY-MM-DDTHH:MM or YYYY-MM-DD HH:MM
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(raw, fmt)
            if is_end:
                return dt.replace(second=59, microsecond=999999)
            return dt.replace(second=0, microsecond=0)
        except ValueError:
            pass
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Invalid report date boundary; use ISO 8601.") from exc
    return parsed.astimezone(VIETNAM_TZ).replace(tzinfo=None) if parsed.tzinfo else parsed


def resolve_time_range(
    time_range: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Tuple[Optional[datetime], Optional[datetime], str]:
    """
    Dynamically resolve time range presets or custom boundaries relative to the current clock.
    Strictly avoids hardcoded project dates. Default: last 30 days.
    """
    if now is None:
        now = _get_current_vn_time()
    elif now.tzinfo:
        now = now.astimezone(VIETNAM_TZ).replace(tzinfo=None)

    tr = (time_range or "").strip().lower()

    if tr in ("last_15m", "15m", "last_1h", "1h", "today"):
        start = (now.replace(hour=0, minute=0, second=0, microsecond=0)
                 if tr == "today" else now - timedelta(minutes=15 if tr in ("last_15m", "15m") else 60))
        return start, now, f"{tr} ({start:%d/%m/%Y %H:%M:%S} to {now:%d/%m/%Y %H:%M:%S}) UTC+7"
    if tr in ("last_24h", "24h", "1d"):
        start = now - timedelta(hours=24)
        end = now
        label = f"Last 24 Hours ({start.strftime('%Y-%m-%d %H:%M')} to {end.strftime('%Y-%m-%d %H:%M')})"
        return start, end, label

    elif tr in ("last_7d", "7d", "week"):
        start = now - timedelta(days=7)
        end = now
        label = f"Last 7 Days ({start.strftime('%Y-%m-%d')} to {end.strftime('%Y-%m-%d')})"
        return start, end, label

    elif tr in ("last_30d", "30d", "monthly"):
        start = now - timedelta(days=30)
        end = now
        label = f"Last 30 Days ({start.strftime('%Y-%m-%d')} to {end.strftime('%Y-%m-%d')})"
        return start, end, label

    elif tr in ("this_month", "current_month"):
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end = now
        label = f"This Month ({start.strftime('%Y-%m-%d')} to {end.strftime('%Y-%m-%d')})"
        return start, end, label

    elif tr in ("prev_month", "previous_month", "last_month"):
        # First day of this month
        first_this_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        # Last second of previous month
        end = first_this_month - timedelta(seconds=1)
        # First day of previous month
        start = end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        label = f"Previous Month ({start.strftime('%Y-%m-%d')} to {end.strftime('%Y-%m-%d')})"
        return start, end, label

    elif tr in ("all", "all_time"):
        return None, None, "All Time (Complete Historical Audit Archive)"

    elif start_date or end_date:
        start = _parse_boundary(start_date, is_end=False)
        end = _parse_boundary(end_date, is_end=True)
        if start and end and start > end:
            raise ValueError(
                f"Invalid date range: Start date ({start.strftime('%Y-%m-%d %H:%M')}) cannot be after End date ({end.strftime('%Y-%m-%d %H:%M')})."
            )
        s_str = start.strftime("%Y-%m-%d %H:%M") if start else "Beginning of Records"
        e_str = end.strftime("%Y-%m-%d %H:%M") if end else "Present"
        return start, end, f"Custom Range ({s_str} to {e_str})"

    else:
        # Default fallback is always dynamic Last 30 Days
        start = now - timedelta(days=30)
        end = now
        label = f"Last 30 Days ({start.strftime('%Y-%m-%d')} to {end.strftime('%Y-%m-%d')})"
        return start, end, label


def _build_enterprise_a4_pdf_bytes(
    report_type: str, metadata: Dict[str, str], rows: List[Dict[str, object]],
) -> bytes:
    """Render a paginated A4 audit report with embedded Vietnamese Unicode fonts."""
    import io
    from pathlib import Path
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle

    font_candidates = (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    )
    font_path = next((path for path in font_candidates if path.is_file()), None)
    if font_path is None:
        raise RuntimeError("PDF export requires a Vietnamese Unicode font (DejaVu Sans or Arial).")
    font_name = "SDNFlowGuardUnicode"
    if font_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font_name, str(font_path)))
    body = ParagraphStyle("AuditCell", fontName=font_name, fontSize=7, leading=10, wordWrap="CJK")
    heading = ParagraphStyle("AuditTitle", parent=body, fontSize=14, leading=19, textColor=colors.HexColor("#102a43"))
    def paragraph(value, style=body):
        return Paragraph(escape(str(value if value is not None else "N/A")), style)

    title = "Security Events & Anomaly Reports" if report_type == "anomalies" else "Defense Decisions & Audit Logs"
    story = [paragraph("SDNFlowGuard - " + title, heading), Spacer(1, 12)]
    for label, value in (
        ("Time Range", metadata.get("display_period")),
        ("Timezone", DEFAULT_TIMEZONE),
        ("Generated At", metadata.get("generated_at")),
        ("Total Records", len(rows)),
        ("Filters", metadata.get("filters_applied", "None")),
        ("Dataset Scope", "Security events only; raw telemetry samples are excluded." if report_type == "anomalies" else "Defense decisions only; raw telemetry samples are excluded."),
        ("Execution", "Each record retains its recorded outcome. DRY_RUN does not change the dataplane."),
    ):
        story.extend([paragraph(f"{label}: {value}"), Spacer(1, 4)])
    story.append(Spacer(1, 12))
    if report_type == "anomalies":
        columns = [("Time (UTC+7)", "timestamp", 96), ("Class", "provenance", 48),
                   ("Source IP", "source_ip", 62), ("Destination", "destination_ip", 62),
                   ("Event", "event", 138), ("Score", "score", 33),
                   ("Severity", "severity", 42), ("Sensor", "source", 42)]
    else:
        columns = [("Time (UTC+7)", "timestamp", 100), ("Action", "action_type", 72),
                   ("Target IP", "source_ip", 65), ("Initiation", "initiation_source", 57),
                   ("Outcome", "enforcement_mode_short", 70), ("Policy Basis / Reason", "reason", 159)]
    if rows:
        table_rows = [[paragraph(label) for label, _, _ in columns]]
        table_rows.extend([[paragraph(row.get(key)) for _, key, _ in columns] for row in rows])
        table = LongTable(table_rows, colWidths=[width for _, _, width in columns], repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce7f2")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f6fa")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#ccd6e0")),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(table)
    else:
        story.append(paragraph("NO AUDIT RECORDS MATCHING ACTIVE FILTERS IN THIS WINDOW"))

    def footer(canvas, doc):
        canvas.setFont(font_name, 7)
        canvas.drawString(36, 25, "SDNFlowGuard | Vietnam Time (UTC+7)")
        canvas.drawRightString(559, 25, f"Page {doc.page}")

    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=(595, 842), leftMargin=36, rightMargin=36,
                                 topMargin=36, bottomMargin=45, pageCompression=0, pdfVersion=(1, 4))
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()


def _action_outcome(item):
    """Use persisted evidence; unlabelled historical requests are not proof of execution."""
    text = f"{item.get('action_type', '')} {item.get('reason', '')}".upper()
    if "REJECTED" in text:
        return "REJECTED"
    if "ROLLBACK_SKIPPED" in text or "RULE_NOT_FOUND" in text:
        return "SKIPPED"
    if "FAILED" in text or "VALIDATION_ERROR" in text or "CONTROLLER_UNAVAILABLE" in text:
        return "FAILED"
    if "APPROVAL_REQUIRED" in text:
        return "APPROVAL_REQUIRED"
    if "DRY_RUN" in text or "DRY RUN" in text or "SIMULATED" in text:
        return "DRY_RUN"
    if (
        "RULE_INSTALLED" in text
        or "RULE_ALREADY_INSTALLED" in text
        or "RULE_APPLIED" in text
        or "ENFORCED" in text
        or "ROLLBACK_VERIFIED" in text
        or "ROLLBACK_COMPLETED" in text
    ):
        return "VERIFIED"
    return "UNVERIFIED"


class ReportGenerator:
    """Core reporting service handling dynamic time ranges, SOC criteria filtering, KPI computation, and A4 PDF generation."""

    def filter_data_by_date_range(
        self,
        data: List[Dict[str, object]],
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> List[Dict[str, object]]:
        """Filter telemetry events by timestamp range (inclusive)."""
        if not data:
            return []

        start_bound = _parse_boundary(start_date, is_end=False)
        end_bound = _parse_boundary(end_date, is_end=True)

        filtered = []
        for item in data:
            ts = _parse_timestamp(item.get("timestamp"))
            if start_bound and ts < start_bound:
                continue
            if end_bound and ts > end_bound:
                continue
            filtered.append(dict(item))
        return filtered

    def filter_data_by_monthly(self, data: List[Dict[str, object]]) -> List[Dict[str, object]]:
        """Legacy retention window filter (dynamically resolves to last 30 days)."""
        start_bound, end_bound, _ = resolve_time_range("last_30d")
        filtered = []
        for item in data:
            ts = _parse_timestamp(item.get("timestamp"))
            if start_bound and ts < start_bound:
                continue
            if end_bound and ts > end_bound:
                continue
            filtered.append(dict(item))
        return filtered

    def get_kpi_summary(
        self,
        start_bound: Optional[datetime] = None,
        end_bound: Optional[datetime] = None,
    ) -> Dict[str, int]:
        """Compute high-level SOC metrics for the given time window without hardcoding."""
        all_anomalies = get_anomalies()
        all_actions = get_actions()

        sec_events = 0
        for item in all_anomalies:
            ts = _parse_timestamp(item.get("timestamp"))
            if start_bound and ts < start_bound:
                continue
            if end_bound and ts > end_bound:
                continue
            sec_events += 1

        defense_decisions = 0
        simulated_actions = 0
        enforced_actions = 0
        for item in all_actions:
            ts = _parse_timestamp(item.get("timestamp"))
            if start_bound and ts < start_bound:
                continue
            if end_bound and ts > end_bound:
                continue
            defense_decisions += 1
            outcome = _action_outcome(item)
            simulated_actions += int(outcome == "DRY_RUN")
            enforced_actions += int(outcome == "VERIFIED")

        return {
            "security_events": sec_events,
            "defense_decisions": defense_decisions,
            "simulated_actions": simulated_actions,
            "enforced_actions": enforced_actions,
        }

    def generate_report(
        self,
        report_type: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        time_range: Optional[str] = None,
        severity: Optional[str] = None,
        action_type: Optional[str] = None,
        source_ip: Optional[str] = None,
        initiation_source: Optional[str] = None,
    ) -> Dict[str, object]:
        """
        Generate structured JSON audit report with dynamic SOC filtering and KPI statistics.
        Supports:
        - Dynamic time ranges: 'last_24h', 'last_7d', 'last_30d' (default), 'this_month', 'prev_month', 'all', 'custom'
        - Contextual filters: severity (high/medium/low), action_type, source_ip, initiation_source
        """
        is_anomalies = report_type == "anomalies"
        if is_anomalies:
            raw_data = get_anomalies()
        elif report_type == "actions":
            raw_data = get_actions()
        else:
            raise ValueError("Invalid report type. Expected 'anomalies' or 'actions'.")

        # Resolve dynamic date range relative to current clock
        start_bound, end_bound, display_period = resolve_time_range(
            time_range=time_range,
            start_date=start_date,
            end_date=end_date,
        )

        # 1. Filter by time window
        time_filtered = []
        for item in raw_data:
            ts = _parse_timestamp(item.get("timestamp"))
            if start_bound and ts < start_bound:
                continue
            if end_bound and ts > end_bound:
                continue
            time_filtered.append(dict(item))

        # 2. Enrich and filter by contextual SOC criteria
        filtered_data = []
        filter_descriptions = []

        target_sev = (severity or "").strip().lower()
        if target_sev and target_sev != "all":
            filter_descriptions.append(f"Severity: {target_sev.upper()}")

        target_act = (action_type or "").strip().lower()
        if target_act and target_act != "all":
            filter_descriptions.append(f"Action: {target_act.capitalize()}")

        target_ip = (source_ip or "").strip()
        if target_ip:
            filter_descriptions.append(f"IP: {target_ip}")

        target_init = (initiation_source or "").strip().lower()
        if target_init and target_init != "all":
            filter_descriptions.append(f"Source: {target_init.capitalize()}")

        for item in time_filtered:
            enriched = dict(item)

            if is_anomalies:
                # Severity categorization
                try:
                    score_val = int(item.get("score") or 0)
                except (ValueError, TypeError):
                    score_val = 0
                if score_val >= 85:
                    sev = "Critical"
                elif score_val >= 70:
                    sev = "High"
                elif score_val >= 40:
                    sev = "Medium"
                else:
                    sev = "Low"
                enriched["severity"] = sev

                # Check severity filter
                if target_sev and target_sev != "all":
                    if target_sev == "high" and score_val < 70:
                        continue
                    elif target_sev == "medium" and not (40 <= score_val < 70):
                        continue
                    elif target_sev == "low" and score_val >= 40:
                        continue
                    elif target_sev == "critical" and score_val < 85:
                        continue

                # Check IP filter
                if target_ip:
                    src_ip = str(item.get("source_ip") or "")
                    dst_ip = str(item.get("destination_ip") or "")
                    if target_ip not in src_ip and target_ip not in dst_ip:
                        continue

                # Provenance tag
                explicit_provenance = str(item.get("provenance") or "").upper()
                if explicit_provenance in ("LIVE", "HISTORICAL", "SAMPLE", "TEST"):
                    enriched["provenance"] = explicit_provenance
                else:
                    src_val = str(item.get("source") or "").lower()
                    enriched["provenance"] = "TEST" if src_val in ("test", "fixture") else "HISTORICAL"

                enriched["destination_ip"] = item.get("destination_ip") or "0.0.0.0"

            else:
                # Defense Decisions (actions)
                act_str = str(item.get("action_type") or "")
                act_lower = act_str.lower()
                init_src = str(item.get("admin_or_automated") or "Automated")

                # Filter by action type
                if target_act and target_act != "all":
                    action_name = act_lower.split(" [", 1)[0].strip()
                    if target_act == "rollback":
                        action_name = "rollback" if action_name in ("rollback", "unblock") else action_name
                    if target_act != action_name:
                        continue

                # Filter by initiation source
                if target_init and target_init != "all":
                    if target_init == "automated" and "auto" not in init_src.lower():
                        continue
                    elif target_init == "admin" and "admin" not in init_src.lower():
                        continue

                # Filter by IP
                if target_ip:
                    if target_ip not in str(item.get("source_ip") or ""):
                        continue

                enriched["initiation_source"] = init_src
                outcome = _action_outcome(item)
                enriched["enforcement_mode"] = "DRY_RUN (SIMULATED)" if outcome == "DRY_RUN" else outcome
                enriched["enforcement_mode_short"] = outcome
                enriched["enforcement_status"] = outcome

            filtered_data.append(enriched)

        # 3. Calculate KPI summary across the active time window
        kpi_stats = self.get_kpi_summary(start_bound, end_bound)
        if not is_anomalies:
            kpi_stats["defense_decisions"] = len(filtered_data)
            kpi_stats["simulated_actions"] = sum(_action_outcome(item) == "DRY_RUN" for item in filtered_data)
            kpi_stats["enforced_actions"] = sum(_action_outcome(item) == "VERIFIED" for item in filtered_data)

        return {
            "report_type": report_type,
            "time_range": time_range or "last_30d",
            "start_date": start_bound.replace(tzinfo=VIETNAM_TZ).astimezone(timezone.utc).isoformat() if start_bound else None,
            "end_date": end_bound.replace(tzinfo=VIETNAM_TZ).astimezone(timezone.utc).isoformat() if end_bound else None,
            "display_period": display_period,
            "timezone": DEFAULT_TIMEZONE,
            "defense_mode": (os.environ.get("SDNFLOW_DEFENSE_MODE") or "DRY_RUN").strip().upper() or "DRY_RUN",
            "total_records": len(filtered_data),
            "filters_applied": ", ".join(filter_descriptions) if filter_descriptions else "None (All Criteria)",
            "kpi": {
                "total_records": len(filtered_data),
                "security_events": kpi_stats["security_events"],
                "defense_decisions": kpi_stats["defense_decisions"],
                "simulated_actions": kpi_stats["simulated_actions"],
                "enforced_actions": kpi_stats["enforced_actions"],
            },
            "data": filtered_data,
        }

    def generate_pdf_report(
        self,
        report_type: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        time_range: Optional[str] = None,
        severity: Optional[str] = None,
        action_type: Optional[str] = None,
        source_ip: Optional[str] = None,
        initiation_source: Optional[str] = None,
    ) -> bytes:
        """Generate A4 PDF audit report using pure Python."""
        report_json = self.generate_report(
            report_type=report_type,
            start_date=start_date,
            end_date=end_date,
            time_range=time_range,
            severity=severity,
            action_type=action_type,
            source_ip=source_ip,
            initiation_source=initiation_source,
        )
        metadata = {
            "display_period": str(report_json.get("display_period", "")),
            "timezone": str(report_json.get("timezone", DEFAULT_TIMEZONE)),
            "generated_at": f"{_get_current_vn_time().strftime('%d/%m/%Y %H:%M:%S')} UTC+7",
            "defense_mode": str(report_json.get("defense_mode", "DRY_RUN")),
            "filters_applied": str(report_json.get("filters_applied", "None")),
        }
        rows = [dict(row, timestamp=_parse_timestamp(row.get("timestamp")).strftime("%d/%m/%Y %H:%M:%S"))
                for row in (report_json.get("data") or [])]
        return _build_enterprise_a4_pdf_bytes(report_type, metadata, rows)
