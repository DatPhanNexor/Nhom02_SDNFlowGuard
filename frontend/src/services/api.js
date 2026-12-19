// src/services/api.js
import axios from 'axios';
import { API_BASE_URL } from '../config/apiConfig';

const API_URL = `${API_BASE_URL}/api`;

// SQLite CURRENT_TIMESTAMP and the legacy UTC writers omit a timezone suffix.
// Treat only that known ISO/SQLite shape as UTC; preserve explicit offsets.
export const parseUtcTimestamp = (value) => {
    if (value instanceof Date) return value;
    if (typeof value !== 'string' || !value.trim()) return new Date(NaN);
    const normalized = value.trim().replace(' ', 'T');
    const milliseconds = normalized.replace(/(\.\d{3})\d+(?=Z|[+-]\d{2}:\d{2}|$)/, '$1');
    return new Date(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(milliseconds)
        ? `${milliseconds}Z` : milliseconds);
};

const vietnamFormatter = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
});

export const formatVietnamTime = (value) => {
    const date = parseUtcTimestamp(value);
    if (Number.isNaN(date.getTime())) return '—';
    const parts = Object.fromEntries(vietnamFormatter.formatToParts(date).map(({ type, value: part }) => [type, part]));
    return `${parts.day}/${parts.month}/${parts.year} ${parts.hour}:${parts.minute}:${parts.second} UTC+7`;
};

export const actionStatus = (row) => {
    const status = String(row.enforcement_status || row.status || row.action_type || '').toUpperCase();
    if (/REJECT|DENIED/.test(status)) return 'REJECTED_BY_SAFETY_GATE';
    if (/ROLLBACK_SKIPPED|RULE_NOT_FOUND/.test(status)) return 'SKIPPED (NO_RULE)';
    if (/FAIL|ERROR/.test(status)) return 'FAILED';
    if (/ROLLBACK_SIMULATED/.test(status)) return 'ROLLBACK_SIMULATED';
    if (/ROLLBACK_VERIFIED|ROLLBACK_COMPLETED/.test(status)) return 'ROLLED_BACK (VERIFIED)';
    if (row.dry_run === true || /DRY_RUN|SIMULAT/.test(status)) return 'DRY_RUN (SIMULATED)';
    if (/RULE_INSTALLED|RULE_ALREADY_INSTALLED|RULE_APPLIED|ENFORCED/.test(status)) return 'ENFORCED (RULE_INSTALLED)';
    if (/DATAPLANE_VERIFIED/.test(status)) return 'DATAPLANE_VERIFIED';
    if (/STAGED|APPROVAL|PENDING/.test(status)) return status;
    return 'NOT VERIFIED';
};

export const notifyActionsChanged = () => window.dispatchEvent(new Event('sdnflowguard:actions-changed'));

// Schedule after completion, pause hidden tabs, abort and remove listeners on unmount.
export const startPolling = (task, interval = 5000) => {
    let stopped = false;
    let running = false;
    let timer;
    const controller = new AbortController();
    const run = async () => {
        if (stopped || running) return;
        clearTimeout(timer);
        running = true;
        try {
            if (document.visibilityState !== 'hidden') await task(controller.signal);
        } finally {
            running = false;
            if (!stopped) timer = setTimeout(run, interval);
        }
    };
    void run();
    document.addEventListener('visibilitychange', run);
    window.addEventListener('sdnflowguard:actions-changed', run);
    return () => {
        stopped = true;
        clearTimeout(timer);
        controller.abort();
        document.removeEventListener('visibilitychange', run);
        window.removeEventListener('sdnflowguard:actions-changed', run);
    };
};

export const fetchTopology = async () => {
    try {
        const response = await axios.get(`${API_URL}/topology`, { timeout: 5000 });
        return response.data;
    } catch (error) {
        console.error('Error fetching topology:', error);
        throw error;
    }
};
