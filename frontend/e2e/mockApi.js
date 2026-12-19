// Deterministic mocked API layer for offline Playwright E2E smoke tests.
// Never sends live ONOS/ELK/enforcement calls; keeps Safety Gate & DRY_RUN intact.

const ENFORCEMENT_PATHS = [
  '/api/block',
  '/api/allow',
  '/api/unblock',
  '/api/rate-limit',
  '/api/redirect',
  '/api/redirectHoney',
  '/api/defense/rollback',
];

const FIXTURE_NOW_UTC = '2026-12-19T06:00:00Z';

function buildFixtures() {
  return {
    health: {
      status: 'OK',
      service: 'SDNFlowGuard Backend',
      version: '2.0.0',
      defense_mode: 'DRY_RUN',
      database_exists: true,
      step63_evidence_present: true,
      config: {
        defense_mode: 'DRY_RUN',
        api_key_enabled: false,
        onos_url: 'http://onos:8181/onos/v1',
        elk_url: 'http://elasticsearch:9200',
        db_path: '/app/database/sdnflowguard.db',
        allowlist_ips: ['127.0.0.1', '::1', '10.0.0.254'],
      },
    },
    serviceStatus: {
      overall_status: 'ONLINE',
      defense_mode: 'DRY_RUN',
      timestamp_utc: FIXTURE_NOW_UTC,
      services: {
        backend: { status: 'ONLINE', port: 5000 },
        onos: { status: 'ONLINE', port: 8181 },
        openflow: { status: 'ONLINE', port: 6653 },
        elasticsearch: { status: 'ONLINE', port: 9200 },
        logstash: { status: 'ONLINE', port: 18080 },
        kibana: { status: 'ONLINE', port: 5601 },
      },
    },
    detectorStatus: {
      data: {
        state: 'ACTIVE',
        running: true,
        cycles: 42,
        threshold_pps: 15,
        live_alerts_recorded: 1,
        test_alerts_recorded: 0,
        message: 'Monitoring active - Mocked fixture telemetry',
        collector: {
          state: 'HEALTHY',
          running: true,
          cycles: 42,
          events_sent_total: 420,
          dropped_events_total: 0,
          buffered_events: 0,
          buffer_capacity: 200,
          buffer_utilization_pct: 0.0,
          last_cycle_utc: FIXTURE_NOW_UTC,
        },
      },
    },
    topology: {
      status: 'ONLINE',
      source: 'ONOS_MOCK_FIXTURE',
      devices: [
        { id: 'of:0000000000000001', available: true, type: 'SWITCH', role: 'MASTER', sw: 'Open vSwitch' },
        { id: 'of:0000000000000002', available: true, type: 'SWITCH', role: 'MASTER', sw: 'Open vSwitch' },
      ],
      hosts: [
        { id: '00:00:00:00:00:01/None', mac: '00:00:00:00:00:01', ipAddresses: ['10.0.0.1'], locations: [{ elementId: 'of:0000000000000001', port: '1' }] },
        { id: '00:00:00:00:00:02/None', mac: '00:00:00:00:00:02', ipAddresses: ['10.0.0.2'], locations: [{ elementId: 'of:0000000000000001', port: '2' }] },
      ],
      links: [
        { src: { device: 'of:0000000000000001', port: '3' }, dst: { device: 'of:0000000000000002', port: '1' }, state: 'ACTIVE', type: 'DIRECT' },
      ],
    },
    liveFlows: {
      status: 'ONLINE',
      count: 2,
      flows: [
        {
          id: 'flow-1',
          device_id: 'of:0000000000000001',
          table_id: '0',
          priority: 40000,
          app_id: 'org.onosproject.core',
          state: 'ADDED',
          packets: 120,
          bytes: 12480,
          duration_seconds: 300,
          source_ip: '10.0.0.2/32',
          destination_ip: '10.0.0.1/32',
          output_port: '1',
          match_criteria: 'IPV4_SRC=10.0.0.2/32, IPV4_DST=10.0.0.1/32',
          has_ip_match: true,
        },
        {
          id: 'flow-2',
          device_id: 'of:0000000000000001',
          table_id: '0',
          priority: 5,
          app_id: 'org.onosproject.fwd',
          state: 'ADDED',
          packets: 48,
          bytes: 3840,
          duration_seconds: 300,
          source_ip: null,
          destination_ip: null,
          output_port: 'CONTROLLER',
          match_criteria: 'ETH_TYPE=0x0806',
          has_ip_match: false,
        },
      ],
    },
    livePortStats: {
      source: 'ONOS',
      status: 'ONLINE',
      sample_time: 1797660000,
      timestamp_utc: FIXTURE_NOW_UTC,
      devices: [
        {
          device: 'of:0000000000000001',
          ports: [
            { port: 1, bytesReceived: 8000, bytesSent: 8320, packetsReceived: 80, packetsSent: 88 },
          ],
        },
      ],
    },
    storedFlows: {
      data: [
        {
          id: 'flow-1',
          flow_key: 'of:0000000000000001|0|flow-1',
          device_id: 'of:0000000000000001',
          table_id: '0',
          priority: 40000,
          app_id: 'org.onosproject.core',
          state: 'ADDED',
          lifecycle_state: 'ACTIVE',
          source_ip: '10.0.0.2/32',
          destination_ip: '10.0.0.1/32',
          output_port: '1',
          bytes: 12480,
          bandwidth: 12480,
          packets: 120,
          duration_seconds: 300,
          match_criteria: 'IPV4_SRC=10.0.0.2/32',
          first_seen_utc: FIXTURE_NOW_UTC,
          last_seen_utc: FIXTURE_NOW_UTC,
          provenance: 'LIVE',
        },
      ],
      pagination: { page: 1, page_size: 25, total: 1, total_pages: 1 },
      counts: { total: 1, active: 1, removed: 0, historical: 0 },
      sync_status: 'HEALTHY',
      last_synced_utc: FIXTURE_NOW_UTC,
      stale: false,
    },
    anomalies: {
      data: [
        {
          id: 1,
          timestamp: FIXTURE_NOW_UTC,
          source: 'SDNFlowGuard-AnomalyDetector',
          event: 'Sustained High Packet Rate (SUSPECTED)',
          score: 78,
          source_ip: '10.0.0.2',
          destination_ip: '10.0.0.1',
          provenance: 'LIVE',
          verification_status: 'SUSPECTED_PORT_ANOMALY',
          severity: 'High',
        },
      ],
    },
    actions: {
      data: [
        {
          id: 1,
          timestamp: FIXTURE_NOW_UTC,
          action_type: 'Block [DRY_RUN]',
          source_ip: '10.0.0.2/32',
          reason: 'Simulated block evaluated by Safety Gate in DRY_RUN mode.',
          admin_or_automated: 'Admin',
          dry_run: true,
          enforcement_status: 'DRY_RUN_SIMULATED',
        },
      ],
    },
    settings: {
      'Detection Mode': 'balanced',
      'SDN Controller IP': '127.0.0.1',
      'SIEM Cluster IP': '127.0.0.1',
      'Honeypot Server IP': '10.0.0.6',
      runtime_config: {
        defense_mode: 'DRY_RUN',
        api_key_enabled: false,
        onos_url: 'http://onos:8181/onos/v1',
        elk_url: 'http://elasticsearch:9200',
        db_path: '/app/database/sdnflowguard.db',
        allowlist_ips: ['127.0.0.1', '::1', '10.0.0.254'],
      },
    },
    evidenceCorrelation: {
      status: 'SUCCESS',
      data: {
        step: 64,
        evidence_type: 'onos_host_correlated_packet_observation',
        evidence_source_file: 'ingress_icmp_fixture.json',
        device_id: 'of:0000000000000001',
        first_packet_clock: '10:00:00.000000',
        last_packet_clock: '10:00:05.000000',
        time_verification: { historical_alert_correlation_verified: false, capture_clock_quality: 'Local capture clock' },
        security_assessment: { overall_policy_decision: 'OBSERVE' },
        correlated_observations: [
          {
            switch_id: 'of:0000000000000001',
            ingress_port: '1',
            interface: 's1-eth1',
            observed_source_mac: '00:00:00:00:00:01',
            observed_source_ip: '10.0.0.1',
            packet_count: 12,
            correlation_status: 'CORROBORATED_HOST_OBSERVATION',
            policy_decision: 'OBSERVE',
          },
        ],
      },
    },
    policyEvaluation: {
      status: 'SUCCESS',
      defense_mode: 'DRY_RUN',
      device_id: 'of:0000000000000001',
      evaluations: [
        {
          switch_id: 'of:0000000000000001',
          port_number: 1,
          attached_hosts: ['10.0.0.1'],
          alert_count: 1,
          test_alert_count: 0,
          source_ip_attributed: false,
          policy_decision: 'OBSERVE',
          reason: 'Port-level anomaly only; source IP not independently verified.',
        },
      ],
    },
    elkPortTraffic: {
      status: 'HEALTHY',
      device_id: 'of:0000000000000001',
      port_number: 1,
      count: 2,
      samples: [
        { observed_at_utc: '2026-12-19T05:55:00Z', rx_mbps: 0.11, tx_mbps: 0.12, rx_pps: 12, tx_pps: 14 },
        { observed_at_utc: FIXTURE_NOW_UTC, rx_mbps: 0.14, tx_mbps: 0.15, rx_pps: 15, tx_pps: 16 },
      ],
    },
    elkAlerts: {
      status: 'HEALTHY',
      count: 1,
      alerts: [
        {
          timestamp: FIXTURE_NOW_UTC,
          switch_id: 'of:0000000000000001',
          port_number: 1,
          severity: 'warning',
          peak_pps: 18.5,
          message: 'Sustained port rate above baseline (mocked)',
          test_only: false,
        },
      ],
    },
    reportAnomalies: {
      report_type: 'anomalies',
      time_range: 'last_30d',
      display_period: 'Last 30 Days (2026-11-19 to 2026-12-19)',
      timezone: 'Asia/Ho_Chi_Minh (UTC+07:00)',
      defense_mode: 'DRY_RUN',
      total_records: 1,
      filters_applied: 'None (All Criteria)',
      kpi: { total_records: 1, security_events: 1, defense_decisions: 1, simulated_actions: 1, enforced_actions: 0 },
      data: [
        {
          id: 1,
          timestamp: FIXTURE_NOW_UTC,
          source_ip: '10.0.0.2',
          event: 'Sustained High Packet Rate (SUSPECTED)',
          score: 78,
          severity: 'High',
          provenance: 'LIVE',
          verification_status: 'SUSPECTED_PORT_ANOMALY',
        },
      ],
    },
  };
}

async function installApiMocks(page) {
  const fixtures = buildFixtures();
  const enforcementCalls = [];

  await page.route('**/api/**', async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const pathname = url.pathname;

    if (ENFORCEMENT_PATHS.includes(pathname) && req.method() !== 'GET') {
      enforcementCalls.push({ method: req.method(), pathname });
      await route.fulfill({
        status: 403,
        contentType: 'application/json',
        body: JSON.stringify({ status: 'BLOCKED_BY_E2E_GUARDRAIL', executed: false }),
      });
      return;
    }

    const respond = (payload, status = 200) =>
      route.fulfill({
        status,
        contentType: 'application/json',
        body: JSON.stringify(payload),
      });

    if (pathname === '/api/health') return respond(fixtures.health);
    if (pathname === '/api/service-status') return respond(fixtures.serviceStatus);
    if (pathname === '/api/detector-status') return respond(fixtures.detectorStatus);
    if (pathname === '/api/collector-status') return respond({ data: fixtures.detectorStatus.data.collector });
    if (pathname === '/api/topology') return respond(fixtures.topology);
    if (pathname === '/api/live-flows') return respond(fixtures.liveFlows);
    if (pathname === '/api/live-port-stats') return respond(fixtures.livePortStats);
    if (pathname === '/api/get-flows') return respond(fixtures.storedFlows);
    if (pathname === '/api/get-anomalies') return respond(fixtures.anomalies);
    if (pathname === '/api/get-actions') return respond(fixtures.actions);
    if (pathname === '/api/get-settings') return respond(fixtures.settings);
    if (pathname === '/api/defense/evidence-correlation') return respond(fixtures.evidenceCorrelation);
    if (pathname === '/api/defense/policy-evaluation') return respond(fixtures.policyEvaluation);
    if (pathname === '/api/elk/port-traffic') return respond(fixtures.elkPortTraffic);
    if (pathname === '/api/elk/security-alerts') return respond(fixtures.elkAlerts);
    if (pathname === '/api/get-report' || pathname === '/api/report-preview') return respond(fixtures.reportAnomalies);
    if (pathname === '/api/get-documents-by-ip' || pathname === '/api/elk/search') {
      return respond({ status: 'HEALTHY', count: 0, documents: [], data: [] });
    }
    if (pathname === '/api/chatbot') {
      return respond({ response: 'Mocked read-only SDN Assistant response (DRY_RUN).', status: 'OK' });
    }

    return respond({ status: 'OK', data: [] });
  });

  return { enforcementCalls };
}

module.exports = { installApiMocks };
