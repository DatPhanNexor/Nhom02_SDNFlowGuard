import React from 'react';
import '@testing-library/jest-dom';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import axios from 'axios';
import { LanguageProvider } from '../i18n/LanguageContext';
import { ThemeProvider } from '../theme/ThemeContext';
import DecisionLogs from '../pages/DecisionLogs';
import { actionStatus, formatVietnamTime, startPolling } from '../services/api';

jest.mock('axios', () => ({
  __esModule: true,
  default: {
    get: jest.fn(),
  },
}));

const mockDecisionData = {
  data: {
    data: [
      {
        timestamp: '2025-01-17 16:49:32',
        action_type: 'Redirect',
        admin_or_automated: 'Automated',
        reason: 'Redirected traffic from 10.0.0.1 to intermediate switch of:0000000000000003.',
        source_ip: '10.0.0.1',
      },
      {
        timestamp: '2025-01-13 02:50:45',
        action_type: 'Rate Limit',
        admin_or_automated: 'Automated',
        reason: 'Rate limited 10.0.0.1 (0A:47:01:10:4D:6D) to 50 bps.',
        source_ip: '10.0.0.1',
      },
      {
        timestamp: '2025-01-13 02:46:59',
        action_type: 'Block',
        admin_or_automated: 'Admin',
        reason: 'Blocked traffic for 10.0.0.1/32 to 10.0.0.2/32.',
        source_ip: '10.0.0.1/32',
      },
      {
        timestamp: '2026-11-20 10:15:00',
        action_type: 'Unblock',
        admin_or_automated: 'Admin',
        reason: 'Operator approved rollback of ACL rule for 10.0.0.5.',
        source_ip: '10.0.0.5',
      },
    ],
  },
};

function renderDecisionLogs(locale = 'vi') {
  window.localStorage.setItem('sdnflowguard_locale', locale);
  return render(
    <ThemeProvider>
      <LanguageProvider>
        <DecisionLogs />
      </LanguageProvider>
    </ThemeProvider>
  );
}

describe('DecisionLogs Enterprise Layout & Audit Integrity', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    axios.get.mockResolvedValue(mockDecisionData);
  });

  test('renders page header, telemetry badges, and two separated cards', async () => {
    renderDecisionLogs('en');

    // Title & subtitle
    expect(await screen.findByText('Policy Decision & Enforcement Logs')).toBeInTheDocument();
    expect(screen.getByText(/Audit trail of defense policy decisions/i)).toBeInTheDocument();

    // Telemetry Badges
    expect(screen.getByText(/Storage: SQLite/i)).toBeInTheDocument();
    expect(screen.getByText(/Mode: DRY_RUN/i)).toBeInTheDocument();
    const recordBadges = await screen.findAllByText(/Showing 4 of 4 records/i);
    expect(recordBadges.length).toBeGreaterThanOrEqual(1);

    // Two cards
    expect(screen.getByText('Audit Filters')).toBeInTheDocument();
    expect(screen.getByText('Network Policy Audit Records')).toBeInTheDocument();
  });

  test('accurately identifies historical legacy log without mutating database', async () => {
    renderDecisionLogs('vi');

    await screen.findByText(/50 bps/i);

    // Look for Historical Log tag
    const historicalTag = screen.getByText('Bản ghi lịch sử (Legacy Log)');
    expect(historicalTag).toBeInTheDocument();
  });

  test('filters audit records by action type', async () => {
    renderDecisionLogs('en');

    await screen.findByText(/Redirected traffic from 10.0.0.1/i);

    // Filter by Block action
    const actionSelect = screen.getByLabelText('Action Type:');
    fireEvent.change(actionSelect, { target: { value: 'block' } });

    await waitFor(() => {
      expect(screen.getByText(/Blocked traffic for 10.0.0.1\/32/i)).toBeInTheDocument();
    });
    expect(screen.queryByText(/Redirected traffic from 10.0.0.1/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/50 bps/i)).not.toBeInTheDocument();
  });

  test('filters audit records by initiation source (Automated vs Admin)', async () => {
    renderDecisionLogs('en');

    await screen.findByText(/Redirected traffic from 10.0.0.1/i);

    // Filter by Admin
    const sourceSelect = screen.getByLabelText('Initiation Source:');
    fireEvent.change(sourceSelect, { target: { value: 'admin' } });

    await waitFor(() => {
      expect(screen.getByText(/Blocked traffic for 10.0.0.1\/32/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Operator approved rollback/i)).toBeInTheDocument();
    expect(screen.queryByText(/Redirected traffic from 10.0.0.1/i)).not.toBeInTheDocument();
  });

  test('searches by IP keyword and resets filters properly', async () => {
    renderDecisionLogs('vi');

    await screen.findByText(/Redirected traffic from 10.0.0.1/i);

    const searchInput = screen.getByPlaceholderText(/Lọc theo IP/i);
    fireEvent.change(searchInput, { target: { value: '10.0.0.5' } });

    expect(await screen.findByText('Operator approved rollback of ACL rule for 10.0.0.5.')).toBeInTheDocument();
    expect(screen.queryByText(/10.0.0.1\/32/i)).not.toBeInTheDocument();

    // Reset button appears
    const resetButtons = screen.getAllByTitle(/Đặt lại bộ lọc/i);
    fireEvent.click(resetButtons[0]);

    await waitFor(() => {
      expect(searchInput.value).toBe('');
    });
    expect(screen.getByText(/Blocked traffic for 10.0.0.1\/32/i)).toBeInTheDocument();
  });

  test('distinguishes automated initiation from unverified dataplane status', async () => {
    renderDecisionLogs('vi');

    await screen.findByText(/Redirected traffic from 10.0.0.1/i);

    // Check that automated source badge is rendered
    const automatedBadges = screen.getAllByText('Hệ thống tự động (Safety Gate)');
    expect(automatedBadges.length).toBeGreaterThanOrEqual(1);

    // Check that unverified dataplane subtext is rendered
    const dryRunStatuses = screen.getAllByText('NOT VERIFIED');
    expect(dryRunStatuses.length).toBeGreaterThanOrEqual(1);
  });
});

describe('Vietnam time and audit refresh', () => {
  test('converts legacy UTC, explicit UTC and offsets exactly once, including midnight', () => {
    expect(formatVietnamTime('2026-12-12 14:13:40')).toBe('12/12/2026 21:13:40 UTC+7');
    expect(formatVietnamTime('2026-12-12T14:13:40Z')).toBe('12/12/2026 21:13:40 UTC+7');
    expect(formatVietnamTime('2026-12-12T21:13:40+07:00')).toBe('12/12/2026 21:13:40 UTC+7');
    expect(formatVietnamTime('2026-12-12T18:05:09Z')).toBe('13/12/2026 01:05:09 UTC+7');
    expect(formatVietnamTime('invalid')).toBe('—');
  });

  test('reject and failure take precedence over simulation', () => {
    expect(actionStatus({ status: 'REJECTED_BY_SAFETY_GATE', dry_run: true })).toBe('REJECTED_BY_SAFETY_GATE');
    expect(actionStatus({ status: 'FAILED', dry_run: true })).toBe('FAILED');
    expect(actionStatus({ status: 'ROLLBACK_SIMULATED', dry_run: true })).toBe('ROLLBACK_SIMULATED');
    expect(actionStatus({ action_type: 'Block' })).toBe('NOT VERIFIED');
  });

  test('polling waits for completion and aborts on cleanup', async () => {
    jest.useFakeTimers();
    let resolve;
    let capturedSignal;
    const task = jest.fn((signal) => { capturedSignal = signal; return new Promise((done) => { resolve = done; }); });
    const stop = startPolling(task, 5000);
    expect(task).toHaveBeenCalledTimes(1);
    jest.advanceTimersByTime(20000);
    expect(task).toHaveBeenCalledTimes(1);
    resolve();
    await Promise.resolve();
    jest.advanceTimersByTime(5000);
    expect(task).toHaveBeenCalledTimes(2);
    stop();
    expect(capturedSignal.aborted).toBe(true);
    resolve();
    await Promise.resolve();
    jest.advanceTimersByTime(10000);
    expect(task).toHaveBeenCalledTimes(2);
    jest.useRealTimers();
  });
});
