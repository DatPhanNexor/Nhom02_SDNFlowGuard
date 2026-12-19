import React, { useEffect, useRef, useState, useCallback, useMemo } from 'react';
import { Network } from 'vis-network';
import axios from 'axios';
import OnosLiveFlows from './OnosLiveFlows';
import { API_BASE_URL, getApiHeaders } from '../config/apiConfig';
import { useLanguage } from '../i18n/LanguageContext';
import { useTheme } from '../theme/ThemeContext';
import './TrafficOverview.css';
import { formatVietnamTime, notifyActionsChanged, startPolling } from '../services/api';

const TOPOLOGY_POLL_INTERVAL_MS = 5000;

// High-fidelity vector network device icons (SVG Data URIs)
const SWITCH_ICON_ONLINE =
  'data:image/svg+xml;charset=utf-8,' +
  encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60" viewBox="0 0 60 60">
  <rect x="3" y="10" width="54" height="40" rx="8" fill="#0f172a" stroke="#38bdf8" stroke-width="2.5"/>
  <circle cx="11" cy="18" r="2.5" fill="#10b981"/>
  <circle cx="18" cy="18" r="2.5" fill="#10b981"/>
  <path d="M16 30 h28 M38 25 l6 5 -6 5" fill="none" stroke="#38bdf8" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M44 40 h-28 M22 35 l-6 5 6 5" fill="none" stroke="#38bdf8" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="45" y="20" fill="#38bdf8" font-family="monospace" font-size="7" font-weight="bold" text-anchor="middle">SDN</text>
</svg>
`);

const SWITCH_ICON_OFFLINE =
  'data:image/svg+xml;charset=utf-8,' +
  encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60" viewBox="0 0 60 60">
  <rect x="3" y="10" width="54" height="40" rx="8" fill="#334155" stroke="#94a3b8" stroke-width="2"/>
  <circle cx="11" cy="18" r="2.5" fill="#ef4444"/>
  <circle cx="18" cy="18" r="2.5" fill="#ef4444"/>
  <path d="M16 30 h28 M38 25 l6 5 -6 5" fill="none" stroke="#64748b" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M44 40 h-28 M22 35 l-6 5 6 5" fill="none" stroke="#64748b" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="45" y="20" fill="#94a3b8" font-family="monospace" font-size="7" font-weight="bold" text-anchor="middle">OFF</text>
</svg>
`);

const HOST_ICON =
  'data:image/svg+xml;charset=utf-8,' +
  encodeURIComponent(`
<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60" viewBox="0 0 60 60">
  <rect x="8" y="8" width="44" height="32" rx="5" fill="#0f172a" stroke="#0284c7" stroke-width="2.5"/>
  <rect x="13" y="13" width="34" height="22" rx="2" fill="#0284c7" fill-opacity="0.2"/>
  <line x1="17" y1="20" x2="31" y2="20" stroke="#38bdf8" stroke-width="2" stroke-linecap="round"/>
  <line x1="17" y1="26" x2="25" y2="26" stroke="#38bdf8" stroke-width="2" stroke-linecap="round"/>
  <path d="M26 40 v6 h-8 v3 h24 v-3 h-8 v-6 z" fill="#0284c7"/>
  <circle cx="44" cy="15" r="2" fill="#10b981"/>
</svg>
`);

function computeTopologyHash(data, filterMode, isDark) {
  if (!data) return '';
  const devPart = (data.devices || [])
    .map((d) => `${d.id}:${d.available !== false}`)
    .sort()
    .join(';');
  const hostPart = (data.hosts || [])
    .map((h) => {
      const ips = (h.ipAddresses || []).join(',');
      const locs = (h.locations || []).map((l) => `${l.elementId}:${l.port}`).sort().join(',');
      return `${h.id}:${h.mac}:${ips}:${locs}`;
    })
    .sort()
    .join(';');
  const linkPart = (data.links || [])
    .map((l) => `${l.src?.device}:${l.src?.port}->${l.dst?.device}:${l.dst?.port}`)
    .sort()
    .join(';');
  return `${filterMode}|${isDark ? 'dark' : 'light'}|${devPart}|${hostPart}|${linkPart}`;
}

function buildGraphElements(data, language, isDark) {
  const nodes = [];
  const edges = [];
  const processedLinkKeys = new Set();

  const devices = Array.isArray(data?.devices) ? data.devices : [];
  const hosts = Array.isArray(data?.hosts) ? data.hosts : [];
  const links = Array.isArray(data?.links) ? data.links : [];

  // 1. Switch Nodes with Network Device Vector Icons
  devices.forEach((device, index) => {
    const isAvailable = device.available !== false;
    const switchNum = index + 1;
    const shortId = device.id || `sw-${switchNum}`;
    const swName = device.annotations?.datapathDescription || `Switch ${switchNum}`;
    const statusText = isAvailable
      ? (language === 'vi' ? 'Trực tuyến (Khả dụng)' : 'Online (Available)')
      : (language === 'vi' ? 'Mất kết nối (Offline)' : 'Disconnected (Offline)');
    const offlineTag = isAvailable ? '' : (language === 'vi' ? ' [NGOẠI TUYẾN]' : ' [OFFLINE]');

    const tooltip = [
      `🏷️ Switch: ${swName} (${shortId})`,
      `📡 ${language === 'vi' ? 'Trạng thái' : 'Status'}: ${statusText}`,
      `💻 ${language === 'vi' ? 'Phần cứng' : 'Hardware'}: ${device.hw || 'Open vSwitch'} (${device.sw || '3.7.1'})`,
      `⚡ ${language === 'vi' ? 'Giao thức' : 'Protocol'}: ${device.annotations?.protocol || 'OF_13'}`,
      `⏱️ ${language === 'vi' ? 'Lần cuối thấy' : 'Last Seen'}: ${device.humanReadableLastUpdate || (language === 'vi' ? 'Đang hoạt động' : 'Active')}`,
    ].join('\n');

    nodes.push({
      id: device.id,
      label: `Switch ${switchNum}${offlineTag}\n(${shortId})`,
      shape: 'image',
      image: isAvailable ? SWITCH_ICON_ONLINE : SWITCH_ICON_OFFLINE,
      size: 38,
      title: tooltip,
      font: {
        color: isAvailable ? (isDark ? '#f8fafc' : '#0f172a') : (isDark ? '#94a3b8' : '#64748b'),
        size: 12,
        face: 'monospace',
        multi: true,
        bold: true,
        background: isDark ? '#172033' : '#ffffff',
        strokeWidth: 2,
        strokeColor: isAvailable ? (isDark ? '#334155' : '#e0f2fe') : (isDark ? '#1e293b' : '#e2e8f0'),
      },
      margin: 12,
    });
  });

  // 2. End Host Nodes with Workstation Vector Icons
  hosts.forEach((host, index) => {
    const ips = Array.isArray(host.ipAddresses) ? host.ipAddresses : [];
    const primaryIp = ips[0] || (language === 'vi' ? `Host ${index + 1}` : `Host ${index + 1}`);
    const mac = host.mac || '';
    const locations = Array.isArray(host.locations) ? host.locations : [];
    const locationDesc = locations.map((l) => `${l.elementId} (Port ${l.port})`).join(', ') || 'N/A';

    const tooltip = [
      `🖥️ ${language === 'vi' ? 'Thiết bị đầu cuối (Host)' : 'End Host'}: ${primaryIp}`,
      `🆔 ID: ${host.id}`,
      `🌐 IP: ${ips.join(', ') || (language === 'vi' ? 'Chưa cấp IP' : 'No IP')}`,
      `🏷️ MAC: ${mac}`,
      `🔌 ${language === 'vi' ? 'Điểm gắn mạng' : 'Attachment Point'}: ${locationDesc}`,
    ].join('\n');

    nodes.push({
      id: host.id,
      label: `${primaryIp}\n${mac}`,
      shape: 'image',
      image: HOST_ICON,
      size: 30,
      title: tooltip,
      font: {
        color: isDark ? '#f8fafc' : '#0f172a',
        size: 11,
        face: 'sans-serif',
        multi: true,
        background: isDark ? '#172033' : '#ffffff',
        strokeWidth: 2,
        strokeColor: isDark ? '#334155' : '#e0f2fe',
      },
      margin: 10,
    });

    // Host-to-Switch Edges (Dashed)
    locations.forEach((location) => {
      edges.push({
        id: `host-edge-${host.id}-${location.elementId}-${location.port}`,
        from: location.elementId,
        to: host.id,
        label: `port ${location.port}`,
        title: `${language === 'vi' ? 'Liên kết Host' : 'Host Link'}: ${primaryIp} <-> ${location.elementId} (Port ${location.port})`,
        font: {
          size: 10,
          color: isDark ? '#cbd5e1' : '#475569',
          background: isDark ? '#1e293b' : '#f8fafc',
          strokeWidth: 1,
          strokeColor: isDark ? '#334155' : '#cbd5e1',
        },
        color: { color: isDark ? '#38bdf8' : '#0284c7', highlight: '#0ea5e9' },
        dashes: [5, 5],
        width: 2,
      });
    });
  });

  // 3. Inter-switch Links (Preserving parallel physical links while deduplicating directed reverse pairs)
  links.forEach((link) => {
    if (!link?.src?.device || !link?.dst?.device) return;
    const srcDevice = link.src.device;
    const srcPort = link.src.port || '0';
    const dstDevice = link.dst.device;
    const dstPort = link.dst.port || '0';

    const ep1 = `${srcDevice}:${srcPort}`;
    const ep2 = `${dstDevice}:${dstPort}`;
    const linkKey = ep1 < ep2 ? `${ep1}<->${ep2}` : `${ep2}<->${ep1}`;

    if (!processedLinkKeys.has(linkKey)) {
      processedLinkKeys.add(linkKey);
      edges.push({
        id: `inter-switch-${linkKey}`,
        from: srcDevice,
        to: dstDevice,
        label: `p${srcPort} ⇄ p${dstPort}`,
        title: `${language === 'vi' ? 'Liên kết Trunk Switch' : 'Inter-Switch Link'}: ${srcDevice}:${srcPort} <-> ${dstDevice}:${dstPort} (${link.state || 'ACTIVE'})`,
        font: {
          size: 11,
          color: isDark ? '#38bdf8' : '#0369a1',
          background: isDark ? '#0c4a6e' : '#e0f2fe',
          strokeWidth: 1,
          strokeColor: isDark ? '#0284c7' : '#38bdf8',
        },
        color: { color: isDark ? '#38bdf8' : '#0284c7', highlight: '#0ea5e9' },
        width: 3.5,
        smooth: false,
        dashes: false,
      });
    }
  });

  return { nodes, edges };
}

function TrafficOverview() {
  const { language, t } = useLanguage();
  const { isDark } = useTheme();
  const networkRef = useRef(null);
  const networkInstanceRef = useRef(null);
  const lastTopologyHashRef = useRef('');
  const isMountedRef = useRef(true);
  const isFetchingRef = useRef(false);

  const [topologyData, setTopologyData] = useState({
    devices: [],
    hosts: [],
    links: [],
  });
  const [filterMode, setFilterMode] = useState('active_only'); // 'active_only' | 'all'
  const [controllerStatus, setControllerStatus] = useState('CHECKING');
  const [topologyError, setTopologyError] = useState('');
  const [lastUpdated, setLastUpdated] = useState('');
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [flowData, setFlowData] = useState([]);
  const [flowMeta, setFlowMeta] = useState({
    pagination: { page: 1, page_size: 25, total: 0, total_pages: 1 },
    counts: { total: 0, active: 0, removed: 0, historical: 0 },
    sync_status: 'CHECKING',
    last_synced_utc: null,
    stale: false,
    last_error: null,
  });
  const [flowLoadError, setFlowLoadError] = useState(false);
  const [flowLifecycleFilter, setFlowLifecycleFilter] = useState('ALL');
  const [flowSearch, setFlowSearch] = useState('');
  const [flowPage, setFlowPage] = useState(1);
  const [selectedFlowKeys, setSelectedFlowKeys] = useState([]);
  const [syncingFlows, setSyncingFlows] = useState(false);
  const [flowActionMessage, setFlowActionMessage] = useState('');
  const [showRetentionPanel, setShowRetentionPanel] = useState(false);
  const [retentionDays, setRetentionDays] = useState('30');
  const [retentionStart, setRetentionStart] = useState('');
  const [retentionEnd, setRetentionEnd] = useState('');
  const [retentionPreview, setRetentionPreview] = useState(null);
  const [deleteConfirmMode, setDeleteConfirmMode] = useState(null); // 'selected' | 'retention' | null
  const [isDeletingFlows, setIsDeletingFlows] = useState(false);
  const [physicsActive, setPhysicsActive] = useState(true);

  // Fetch Topology from Backend Gateway
  const fetchTopology = useCallback(async (isManual = false) => {
    if (isFetchingRef.current) return;
    isFetchingRef.current = true;
    if (isManual) setIsRefreshing(true);

    try {
      const response = await axios.get(`${API_BASE_URL}/api/topology`, { timeout: 4500 });
      if (!isMountedRef.current) return;

      const devices = Array.isArray(response.data?.devices) ? response.data.devices : [];
      const hosts = Array.isArray(response.data?.hosts) ? response.data.hosts : [];
      const links = Array.isArray(response.data?.links) ? response.data.links : [];

      setTopologyData({ devices, hosts, links });
      const isUnavailable = response.data?.controller_status === 'UNAVAILABLE';
      setControllerStatus(isUnavailable ? 'UNAVAILABLE' : 'ONLINE');
      setTopologyError(isUnavailable ? t('trafficOverview.topologyUnavailable') : '');
      if (!isUnavailable) setLastUpdated(formatVietnamTime(new Date()));
    } catch (error) {
      if (!isMountedRef.current) return;
      setControllerStatus('UNAVAILABLE');
      setTopologyError(t('trafficOverview.topologyUnavailable'));
    } finally {
      isFetchingRef.current = false;
      if (isMountedRef.current) {
        setIsRefreshing(false);
      }
    }
  }, [t]);

  // Safe Polling Interval (every 5s)
  useEffect(() => {
    isMountedRef.current = true;
    fetchTopology();

    const intervalId = setInterval(() => {
      if (document.visibilityState === 'visible') {
        fetchTopology();
      }
    }, TOPOLOGY_POLL_INTERVAL_MS);

    return () => {
      isMountedRef.current = false;
      clearInterval(intervalId);
    };
  }, [fetchTopology]);

  // Fetch Stored SQLite Flow History (paginated, filtered, with staleness metadata)
  const fetchStoredFlows = useCallback(async (signal) => {
    try {
      const params = {
        page: flowPage,
        page_size: 25,
      };
      if (flowLifecycleFilter !== 'ALL') params.lifecycle_state = flowLifecycleFilter;
      if (flowSearch.trim()) params.search = flowSearch.trim();
      const response = await axios.get(`${API_BASE_URL}/api/get-flows`, {
        params,
        timeout: 4500,
        signal,
      });
      if (signal?.aborted) return;
      const body = response.data || {};
      const rows = Array.isArray(body.data) ? body.data : [];
      setFlowData(rows);
      setFlowMeta({
        pagination: body.pagination || { page: flowPage, page_size: 25, total: rows.length, total_pages: 1 },
        counts: body.counts || { total: rows.length, active: 0, removed: 0, historical: rows.length },
        sync_status: body.sync_status || (rows.length > 0 ? 'HISTORICAL_ONLY' : 'NO_DATA'),
        last_synced_utc: body.last_synced_utc || null,
        stale: Boolean(body.stale),
        last_error: body.last_error || null,
      });
      setFlowLoadError(false);
    } catch (error) {
      if (signal?.aborted) return;
      setFlowLoadError(true);
    }
  }, [flowPage, flowLifecycleFilter, flowSearch]);

  useEffect(() => {
    return startPolling(fetchStoredFlows, 10000);
  }, [fetchStoredFlows]);

  const handleSyncFlowsNow = async () => {
    if (syncingFlows) return;
    setSyncingFlows(true);
    setFlowActionMessage('');
    try {
      const res = await axios.post(
        `${API_BASE_URL}/api/save-flows`,
        {},
        { headers: getApiHeaders(), timeout: 10000 }
      );
      const sync = res.data?.sync;
      setFlowActionMessage(
        sync
          ? language === 'vi'
            ? `Đồng bộ ONOS -> SQLite thành công: +${sync.inserted} mới, ${sync.updated} cập nhật, ${sync.marked_removed} đã gỡ.`
            : `ONOS -> SQLite sync complete: +${sync.inserted} inserted, ${sync.updated} updated, ${sync.marked_removed} marked removed.`
          : res.data?.message || (language === 'vi' ? 'Đã đồng bộ snapshot từ ONOS.' : 'Synchronized flow snapshot from ONOS.')
      );
      await fetchStoredFlows();
    } catch (err) {
      setFlowActionMessage(
        err.response?.data?.error ||
          (language === 'vi' ? 'Không thể đồng bộ ONOS -> SQLite.' : 'Failed to synchronize flows from ONOS.')
      );
    } finally {
      setSyncingFlows(false);
    }
  };

  const getRowFlowKey = (flow, idx) => flow.flow_key || flow.id || flow.flow_id || `row-${idx}`;

  const toggleSelectFlow = (key) => {
    setSelectedFlowKeys((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  };

  const toggleSelectAllOnPage = () => {
    const pageKeys = flowData.map((f, i) => getRowFlowKey(f, i));
    const allSelected = pageKeys.length > 0 && pageKeys.every((k) => selectedFlowKeys.includes(k));
    if (allSelected) {
      setSelectedFlowKeys((prev) => prev.filter((k) => !pageKeys.includes(k)));
    } else {
      setSelectedFlowKeys((prev) => Array.from(new Set([...prev, ...pageKeys])));
    }
  };

  const handlePreviewRetention = async () => {
    setFlowActionMessage('');
    const payload = {};
    if (retentionStart && retentionEnd) {
      payload.start_utc = new Date(retentionStart).toISOString();
      payload.end_utc = new Date(retentionEnd).toISOString();
    } else if (retentionDays !== '') {
      payload.older_than_days = Number(retentionDays);
    }
    if (flowLifecycleFilter !== 'ALL') {
      payload.lifecycle_state = flowLifecycleFilter;
    }
    try {
      const res = await axios.post(
        `${API_BASE_URL}/api/flows/retention-preview`,
        payload,
        { headers: getApiHeaders(), timeout: 8000 }
      );
      setRetentionPreview(res.data || null);
    } catch (err) {
      setRetentionPreview(null);
      setFlowActionMessage(
        err.response?.data?.error ||
          (language === 'vi' ? 'Không thể xem trước phạm vi lưu giữ.' : 'Failed to preview retention scope.')
      );
    }
  };

  const handleConfirmDeleteFlows = async () => {
    if (isDeletingFlows || !deleteConfirmMode) return;
    setIsDeletingFlows(true);
    setFlowActionMessage('');
    const payload = {
      confirm: true,
      reason:
        deleteConfirmMode === 'selected'
          ? 'Operator deleted selected stored flow snapshot records'
          : 'Operator executed stored flow retention cleanup',
    };
    if (deleteConfirmMode === 'selected') {
      payload.flow_keys = selectedFlowKeys;
    } else {
      if (retentionStart && retentionEnd) {
        payload.start_utc = new Date(retentionStart).toISOString();
        payload.end_utc = new Date(retentionEnd).toISOString();
      } else if (retentionDays !== '') {
        payload.older_than_days = Number(retentionDays);
      }
      if (flowLifecycleFilter !== 'ALL') {
        payload.lifecycle_state = flowLifecycleFilter;
      }
    }
    try {
      const res = await axios.post(
        `${API_BASE_URL}/api/flows/delete`,
        payload,
        { headers: getApiHeaders(), timeout: 10000 }
      );
      setFlowActionMessage(
        language === 'vi'
          ? `Đã xóa ${res.data?.deleted_count ?? 0} bản ghi lịch sử SQLite (đã ghi audit & tombstone; luật ONOS đang chạy không bị ảnh hưởng).`
          : `Deleted ${res.data?.deleted_count ?? 0} SQLite history record(s) (audit & tombstone recorded; live ONOS rules unaffected).`
      );
      setSelectedFlowKeys([]);
      setRetentionPreview(null);
      setDeleteConfirmMode(null);
      notifyActionsChanged();
      await fetchStoredFlows();
    } catch (err) {
      setFlowActionMessage(
        err.response?.data?.error ||
          (language === 'vi' ? 'Xóa lịch sử bị từ chối hoặc lỗi xác thực.' : 'History deletion rejected or unauthorized.')
      );
    } finally {
      setIsDeletingFlows(false);
    }
  };

  // Filter topology elements based on active_only vs all
  const filteredTopologyData = useMemo(() => {
    const allDevices = topologyData.devices || [];
    const allHosts = topologyData.hosts || [];
    const allLinks = topologyData.links || [];

    if (filterMode === 'all') {
      return { devices: allDevices, hosts: allHosts, links: allLinks };
    }

    // Active Only: only include devices with available !== false
    const activeDevices = allDevices.filter(
      (d) => d.type === 'SWITCH' && d.available !== false
    );
    const activeDeviceIds = new Set(activeDevices.map((d) => d.id));

    // Include hosts attached to active devices
    const activeHosts = allHosts.filter((h) =>
      (h.locations || []).some((l) => activeDeviceIds.has(l.elementId))
    );

    // Include links between active devices
    const activeLinks = allLinks.filter(
      (l) => activeDeviceIds.has(l.src?.device) && activeDeviceIds.has(l.dst?.device)
    );

    return { devices: activeDevices, hosts: activeHosts, links: activeLinks };
  }, [topologyData, filterMode]);

  // Device status counters
  const onlineSwitchesCount = useMemo(
    () => topologyData.devices.filter((d) => d.type === 'SWITCH' && d.available !== false).length,
    [topologyData.devices]
  );
  const offlineSwitchesCount = useMemo(
    () => topologyData.devices.filter((d) => d.type === 'SWITCH' && d.available === false).length,
    [topologyData.devices]
  );

  // Update Vis-network In-Place
  useEffect(() => {
    const newHash = computeTopologyHash(filteredTopologyData, filterMode, isDark);
    const { nodes, edges } = buildGraphElements(filteredTopologyData, language, isDark);

    if (nodes.length === 0) {
      if (networkInstanceRef.current) {
        networkInstanceRef.current.destroy();
        networkInstanceRef.current = null;
      }
      lastTopologyHashRef.current = '';
      return;
    }

    // If topology data did not change, do nothing (no flickering, keep user zoom/pan)
    if (newHash === lastTopologyHashRef.current && networkInstanceRef.current) {
      return;
    }

    const options = {
      nodes: {
        shadow: true,
      },
      edges: {
        smooth: false,
        shadow: false,
      },
      physics: {
        enabled: physicsActive,
        stabilization: {
          enabled: true,
          iterations: 150,
          fit: true,
        },
        barnesHut: {
          gravitationalConstant: -4200,
          springLength: 170,
          springConstant: 0.04,
          damping: 0.09,
          centralGravity: 0.18,
        },
      },
      interaction: {
        hover: true,
        tooltipDelay: 150,
        zoomView: true,
        dragView: true,
      },
    };

    if (networkInstanceRef.current) {
      networkInstanceRef.current.setData({ nodes, edges });
    } else if (networkRef.current) {
      networkInstanceRef.current = new Network(networkRef.current, { nodes, edges }, options);
      // Auto-fit once upon initialization
      networkInstanceRef.current.once('stabilizationIterationsDone', () => {
        if (networkInstanceRef.current) {
          networkInstanceRef.current.fit({ animation: false });
        }
      });
    }

    lastTopologyHashRef.current = newHash;
  }, [filteredTopologyData, language, filterMode, isDark, physicsActive]);

  // Clean unmount
  useEffect(() => {
    return () => {
      if (networkInstanceRef.current) {
        networkInstanceRef.current.destroy();
        networkInstanceRef.current = null;
      }
    };
  }, []);

  // Zoom and pan control handlers
  const handleZoomIn = () => {
    if (networkInstanceRef.current) {
      const scale = networkInstanceRef.current.getScale();
      networkInstanceRef.current.moveTo({ scale: scale * 1.25, animation: { duration: 250 } });
    }
  };

  const handleZoomOut = () => {
    if (networkInstanceRef.current) {
      const scale = networkInstanceRef.current.getScale();
      networkInstanceRef.current.moveTo({ scale: scale * 0.8, animation: { duration: 250 } });
    }
  };

  const handleFitScreen = () => {
    if (networkInstanceRef.current) {
      networkInstanceRef.current.fit({
        animation: { duration: 400, easingFunction: 'easeInOutQuad' },
      });
    }
  };

  const handleTogglePhysics = () => {
    setPhysicsActive((prev) => {
      const next = !prev;
      if (networkInstanceRef.current) {
        networkInstanceRef.current.setOptions({ physics: { enabled: next } });
      }
      return next;
    });
  };

  const totalVisibleSwitches = filteredTopologyData.devices.length;
  const totalVisibleHosts = filteredTopologyData.hosts.length;
  const totalVisibleLinks = filteredTopologyData.links.length;

  return (
    <div className="traffic-overview">
      <div className="traffic-overview-container">
        {/* Header */}
        <div className="traffic-overview-header">
          <h2 className="traffic-overview-title">
            {t('trafficOverview.title')}
          </h2>
          <p className="traffic-overview-subtitle">
            {language === 'vi'
              ? 'Giám sát tôpô mạng SDN thời gian thực, trạng thái thiết bị chuyển mạch và vết luồng OpenFlow'
              : 'Real-time SDN network topology monitoring, switch states, and OpenFlow forwarding traces'}
          </p>
        </div>

        {/* Top Telemetry Control & Status Bar */}
        <div className="topology-controls-bar">
          <div className="topology-status-group">
            <span className={`controller-status-pill ${controllerStatus === 'ONLINE' ? 'online' : 'offline'}`}>
              <span className="pulsing-dot" />
              {controllerStatus === 'ONLINE' ? t('trafficOverview.controllerOnline') : t('trafficOverview.controllerOffline')}
            </span>

            {/* Filter Mode Toggle */}
            <div className="topology-filter-container">
              <button
                type="button"
                onClick={() => setFilterMode('active_only')}
                className={`topology-filter-btn ${filterMode === 'active_only' ? 'active' : ''}`}
                title={language === 'vi' ? 'Chỉ hiển thị các Switch đang kết nối hoạt động' : 'Show only active connected switches'}
              >
                {language === 'vi' ? 'Thiết bị hoạt động' : 'Active Only'}
              </button>
              <button
                type="button"
                onClick={() => setFilterMode('all')}
                className={`topology-filter-btn ${filterMode === 'all' ? 'active' : ''}`}
                title={language === 'vi' ? 'Hiển thị tất cả Switch (kể cả ngoại tuyến)' : 'Show all switches including offline'}
              >
                {language === 'vi' ? 'Tất cả thiết bị' : 'All Devices'}
              </button>
            </div>

            <span className="topology-stat-pill">
              🟢 {onlineSwitchesCount} {language === 'vi' ? 'Trực tuyến' : 'Online'}
              {offlineSwitchesCount > 0 && ` | ⚪ ${offlineSwitchesCount} ${language === 'vi' ? 'Ngoại tuyến' : 'Offline'}`}
            </span>

            <span className="topology-stat-pill">
              🖥️ {totalVisibleHosts} {t('trafficOverview.hostsCount')}
            </span>

            {totalVisibleLinks > 0 && (
              <span className="topology-stat-pill">
                🔗 {totalVisibleLinks} {t('trafficOverview.linksCount')}
              </span>
            )}
          </div>

          <div className="topology-actions-group">
            {lastUpdated && (
              <span className="last-updated-text">
                ⏱️ {t('trafficOverview.lastUpdated')} {lastUpdated}
              </span>
            )}
            <span className="auto-refresh-badge">
              🔄 {t('trafficOverview.autoRefresh')}
            </span>
            <button
              type="button"
              className="refresh-btn"
              onClick={() => fetchTopology(true)}
              disabled={isRefreshing}
            >
              {isRefreshing ? '⏳...' : `🔄 ${t('trafficOverview.refreshNow')}`}
            </button>
          </div>
        </div>

        {topologyError && (
          <div className="topology-error-banner" role="alert">
            ⚠️ {topologyError}
          </div>
        )}

        {/* Network Topology Visualizer Card */}
        <div className="traffic-card topology-card">
          <div className="card-header-bar">
            <div className="card-title-group">
              <h3 className="card-title">{t('trafficOverview.topologySection')}</h3>
              <span className="card-badge-count">
                {totalVisibleSwitches} {t('trafficOverview.switchesCount')} · {totalVisibleHosts} {t('trafficOverview.hostsCount')}
              </span>
            </div>

            {/* Canvas Zoom & View Controls Toolbar */}
            <div className="topology-toolbar">
              <button
                type="button"
                className="canvas-tool-btn"
                onClick={handleZoomIn}
                title={t('trafficOverview.zoomIn')}
                aria-label={t('trafficOverview.zoomIn')}
              >
                🔍+
              </button>
              <button
                type="button"
                className="canvas-tool-btn"
                onClick={handleZoomOut}
                title={t('trafficOverview.zoomOut')}
                aria-label={t('trafficOverview.zoomOut')}
              >
                🔍−
              </button>
              <button
                type="button"
                className="canvas-tool-btn"
                onClick={handleFitScreen}
                title={t('trafficOverview.fitScreen')}
                aria-label={t('trafficOverview.fitScreen')}
              >
                ⛶ {t('trafficOverview.fitScreen')}
              </button>
              <button
                type="button"
                className={`canvas-tool-btn ${physicsActive ? 'tool-active' : ''}`}
                onClick={handleTogglePhysics}
                title={t('trafficOverview.togglePhysics')}
                aria-label={t('trafficOverview.togglePhysics')}
              >
                ⚡ {physicsActive ? (language === 'vi' ? 'Vật lý: BẬT' : 'Physics: ON') : (language === 'vi' ? 'Vật lý: TẮT' : 'Physics: OFF')}
              </button>
            </div>
          </div>

          <div className="topology-canvas-wrapper">
            <div ref={networkRef} className="topology-canvas" />

            {/* Empty State Overlay when no switches are visible */}
            {totalVisibleSwitches === 0 && (
              <div className="topology-empty-overlay">
                <div className="empty-icon">🌐</div>
                <h4>{t('trafficOverview.noSwitchesTitle')}</h4>
                <p>{t('trafficOverview.noSwitchesDesc')}</p>
                <pre className="mininet-code-block">
sudo mn --topo single,3 --controller=remote,ip=127.0.0.1,port=6653 --switch ovsk,protocols=OpenFlow13
                </pre>
                <p className="mininet-tip">
                  💡 {language === 'vi'
                    ? 'Sau khi Mininet kết nối, gõ "pingall" trong terminal Mininet để kích hoạt cơ chế khám phá Host.'
                    : 'After Mininet connects, run "pingall" in the Mininet CLI to trigger host discovery.'}
                </p>
                {offlineSwitchesCount > 0 && filterMode === 'active_only' && (
                  <button
                    type="button"
                    onClick={() => setFilterMode('all')}
                    className="offline-switches-btn"
                  >
                    {language === 'vi'
                      ? `Xem ${offlineSwitchesCount} Switch ngoại tuyến đã lưu vết`
                      : `View ${offlineSwitchesCount} offline switches recorded`}
                  </button>
                )}
              </div>
            )}

            {/* Info Pill when switches are connected but no hosts discovered */}
            {totalVisibleSwitches > 0 && totalVisibleHosts === 0 && (
              <div className="topology-hosts-notice">
                ℹ️ {t('trafficOverview.noHostsNotice')}
              </div>
            )}
          </div>

          {/* Interactive Topology Legend Bar */}
          <div className="topology-legend-bar">
            <div className="legend-item">
              <span className="legend-indicator indicator-switch" />
              <span className="legend-label">{t('trafficOverview.legendSwitch')}</span>
            </div>
            <div className="legend-item">
              <span className="legend-indicator indicator-host" />
              <span className="legend-label">{t('trafficOverview.legendHost')}</span>
            </div>
            <div className="legend-item">
              <span className="legend-indicator indicator-trunk" />
              <span className="legend-label">{t('trafficOverview.legendTrunk')}</span>
            </div>
            <div className="legend-item">
              <span className="legend-indicator indicator-access" />
              <span className="legend-label">{t('trafficOverview.legendHostLink')}</span>
            </div>
          </div>
        </div>

        {/* Real-time ONOS Flow Rules Table Card */}
        <OnosLiveFlows />

        {/* Stored Flow Rules Table Card (SQLite OpenFlow Snapshot History) */}
        <div className="traffic-card stored-flows-card">
          <div className="card-header-bar">
            <div className="card-title-group">
              <h3 className="card-title">{t('trafficOverview.storedFlowsTitle')}</h3>
              <span className="card-badge-count">
                {flowMeta.pagination?.total ?? flowData.length} {t('common.records')}
              </span>
              <span className="topology-stat-pill" title={flowMeta.last_error || ''}>
                {flowLoadError
                  ? 'OFFLINE / STALE'
                  : flowMeta.stale
                    ? `${flowMeta.sync_status} (STALE)`
                    : flowMeta.sync_status}
              </span>
              {flowMeta.last_synced_utc && (
                <span className="last-updated-text">
                  {language === 'vi' ? 'Đồng bộ:' : 'Synced:'} {formatVietnamTime(flowMeta.last_synced_utc)}
                </span>
              )}
            </div>
            <p className="card-subtitle-inline">
              {language === 'vi'
                ? 'Lịch sử snapshot quy tắc luồng OpenFlow trong SQLite (khác với Live ONOS Flow Rules; xóa lịch sử không xóa luật đang chạy trên ONOS).'
                : 'Persisted SQLite OpenFlow rule snapshot history (distinct from Live ONOS Flow Rules; deleting history does not remove active ONOS rules).'}
            </p>
          </div>

          <div className="topology-controls-bar" style={{ marginBottom: 12, flexWrap: 'wrap', gap: 8 }}>
            <div className="topology-status-group" style={{ flexWrap: 'wrap', gap: 8 }}>
              <select
                aria-label={language === 'vi' ? 'Lọc vòng đời luồng' : 'Filter flow lifecycle'}
                value={flowLifecycleFilter}
                onChange={(e) => {
                  setFlowLifecycleFilter(e.target.value);
                  setFlowPage(1);
                }}
                style={{ padding: '6px 10px', borderRadius: 6, border: '1px solid var(--border-color)' }}
              >
                <option value="ALL">
                  {language === 'vi' ? `Tất cả (${flowMeta.counts?.total ?? flowData.length})` : `All (${flowMeta.counts?.total ?? flowData.length})`}
                </option>
                <option value="ACTIVE">
                  {language === 'vi' ? `Đang hoạt động (${flowMeta.counts?.active ?? 0})` : `Active (${flowMeta.counts?.active ?? 0})`}
                </option>
                <option value="REMOVED">
                  {language === 'vi' ? `Đã gỡ (${flowMeta.counts?.removed ?? 0})` : `Removed (${flowMeta.counts?.removed ?? 0})`}
                </option>
                <option value="HISTORICAL">
                  {language === 'vi' ? `Lịch sử cũ (${flowMeta.counts?.historical ?? 0})` : `Historical (${flowMeta.counts?.historical ?? 0})`}
                </option>
              </select>
              <input
                type="text"
                value={flowSearch}
                onChange={(e) => {
                  setFlowSearch(e.target.value);
                  setFlowPage(1);
                }}
                placeholder={language === 'vi' ? 'Tìm IP, Switch, App ID...' : 'Search IP, Switch, App ID...'}
                style={{ padding: '6px 10px', borderRadius: 6, border: '1px solid var(--border-color)', minWidth: 200 }}
              />
            </div>

            <div className="topology-actions-group" style={{ flexWrap: 'wrap', gap: 8 }}>
              <button
                type="button"
                className="refresh-btn"
                onClick={handleSyncFlowsNow}
                disabled={syncingFlows}
              >
                {syncingFlows
                  ? '...'
                  : language === 'vi'
                    ? '🔄 Đồng bộ ONOS'
                    : '🔄 Sync ONOS'}
              </button>
              <button
                type="button"
                className="canvas-tool-btn"
                onClick={() => setShowRetentionPanel((prev) => !prev)}
              >
                {language === 'vi' ? '🧹 Lưu giữ / Xóa theo thời gian' : '🧹 Retention / Time-Range'}
              </button>
              {selectedFlowKeys.length > 0 && (
                <button
                  type="button"
                  className="canvas-tool-btn"
                  style={{ borderColor: '#dc2626', color: '#dc2626' }}
                  onClick={() => setDeleteConfirmMode('selected')}
                >
                  {language === 'vi'
                    ? `🗑️ Xóa đã chọn (${selectedFlowKeys.length})`
                    : `🗑️ Delete Selected (${selectedFlowKeys.length})`}
                </button>
              )}
            </div>
          </div>

          {showRetentionPanel && (
            <div
              style={{
                padding: 12,
                marginBottom: 12,
                borderRadius: 8,
                border: '1px solid var(--border-color)',
                background: 'var(--bg-surface-subtle, #f8fafc)',
                display: 'flex',
                flexWrap: 'wrap',
                gap: 10,
                alignItems: 'center',
              }}
            >
              <label style={{ fontSize: 12.5 }}>
                {language === 'vi' ? 'Cũ hơn (ngày): ' : 'Older than (days): '}
                <input
                  type="number"
                  min="0"
                  value={retentionDays}
                  onChange={(e) => setRetentionDays(e.target.value)}
                  style={{ width: 64, padding: '4px 6px', marginLeft: 4 }}
                />
              </label>
              <label style={{ fontSize: 12.5 }}>
                {language === 'vi' ? 'Từ: ' : 'Start: '}
                <input
                  type="datetime-local"
                  value={retentionStart}
                  onChange={(e) => setRetentionStart(e.target.value)}
                  style={{ padding: '4px 6px' }}
                />
              </label>
              <label style={{ fontSize: 12.5 }}>
                {language === 'vi' ? 'Đến: ' : 'End: '}
                <input
                  type="datetime-local"
                  value={retentionEnd}
                  onChange={(e) => setRetentionEnd(e.target.value)}
                  style={{ padding: '4px 6px' }}
                />
              </label>
              <button type="button" className="canvas-tool-btn" onClick={handlePreviewRetention}>
                {language === 'vi' ? 'Xem trước số bản ghi' : 'Preview Count'}
              </button>
              {retentionPreview && (
                <span style={{ fontSize: 12.5, fontWeight: 600 }}>
                  {language === 'vi'
                    ? `Khớp ${retentionPreview.matched_count} bản ghi SQLite (không xóa ONOS/audit)`
                    : `Matches ${retentionPreview.matched_count} SQLite record(s) (ONOS/audit untouched)`}
                </span>
              )}
              {retentionPreview && retentionPreview.matched_count > 0 && (
                <button
                  type="button"
                  className="canvas-tool-btn"
                  style={{ borderColor: '#dc2626', color: '#dc2626' }}
                  onClick={() => setDeleteConfirmMode('retention')}
                >
                  {language === 'vi' ? 'Xóa lịch sử khớp điều kiện' : 'Delete Matched History'}
                </button>
              )}
            </div>
          )}

          {flowActionMessage && (
            <div className="topology-hosts-notice" role="status" style={{ marginBottom: 10 }}>
              {flowActionMessage}
            </div>
          )}

          {deleteConfirmMode && (
            <div
              role="dialog"
              aria-modal="true"
              style={{
                padding: 14,
                marginBottom: 12,
                borderRadius: 8,
                border: '1px solid #f59e0b',
                background: '#fffbeb',
                color: '#78350f',
              }}
            >
              <p style={{ margin: '0 0 10px 0', fontSize: 13 }}>
                <strong>{language === 'vi' ? 'Xác nhận xóa lịch sử SQLite:' : 'Confirm SQLite History Deletion:'}</strong>{' '}
                {deleteConfirmMode === 'selected'
                  ? language === 'vi'
                    ? `Xóa ${selectedFlowKeys.length} bản ghi snapshot đã chọn? Thao tác này ghi nhận audit trail + tombstone chống replay và KHÔNG xóa luật OpenFlow đang chạy trên ONOS hay bảng Decision Logs.`
                    : `Delete ${selectedFlowKeys.length} selected snapshot record(s)? This records an audit entry + replay-prevention tombstone and does NOT remove live ONOS flow rules or Decision Logs.`
                  : language === 'vi'
                    ? `Xóa ${retentionPreview?.matched_count ?? 0} bản ghi lịch sử theo bộ lọc lưu giữ? Luật ONOS đang chạy và nhật ký kiểm toán được bảo toàn.`
                    : `Delete ${retentionPreview?.matched_count ?? 0} flow history record(s) matching the retention scope? Active ONOS rules and audit logs are preserved.`}
              </p>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  type="button"
                  className="canvas-tool-btn"
                  style={{ background: '#dc2626', color: '#fff', borderColor: '#dc2626' }}
                  onClick={handleConfirmDeleteFlows}
                  disabled={isDeletingFlows}
                >
                  {isDeletingFlows ? '...' : language === 'vi' ? 'Xác nhận xóa lịch sử' : 'Confirm Delete History'}
                </button>
                <button
                  type="button"
                  className="canvas-tool-btn"
                  onClick={() => setDeleteConfirmMode(null)}
                >
                  {t('common.cancel')}
                </button>
              </div>
            </div>
          )}

          {flowData.length === 0 ? (
            <div className="table-empty-box">
              <p>{t('trafficOverview.noStoredFlows')}</p>
            </div>
          ) : (
            <>
              <div className="table-responsive-wrapper">
                <table className="noc-flow-table">
                  <thead>
                    <tr>
                      <th style={{ width: '36px' }}>
                        <input
                          type="checkbox"
                          aria-label={language === 'vi' ? 'Chọn tất cả trên trang' : 'Select all on page'}
                          checked={
                            flowData.length > 0 &&
                            flowData.every((f, i) => selectedFlowKeys.includes(getRowFlowKey(f, i)))
                          }
                          onChange={toggleSelectAllOnPage}
                        />
                      </th>
                      <th style={{ minWidth: '125px' }}>{t('trafficOverview.tableHeaders.sourceIp')}</th>
                      <th style={{ minWidth: '125px' }}>{t('trafficOverview.tableHeaders.destinationIp')}</th>
                      <th style={{ minWidth: '85px' }}>{t('trafficOverview.tableHeaders.protocol')}</th>
                      <th className="col-num" style={{ minWidth: '75px' }}>{t('trafficOverview.tableHeaders.priority')}</th>
                      <th style={{ minWidth: '125px' }}>{t('trafficOverview.tableHeaders.appId')}</th>
                      <th style={{ minWidth: '135px' }}>{t('trafficOverview.tableHeaders.deviceId')}</th>
                      <th className="col-num" style={{ minWidth: '95px' }}>{t('trafficOverview.tableHeaders.bytes')}</th>
                      <th className="col-num" style={{ minWidth: '85px' }}>{t('trafficOverview.tableHeaders.duration')}</th>
                      <th className="col-num" style={{ minWidth: '85px' }}>{t('trafficOverview.tableHeaders.packets')}</th>
                      <th style={{ minWidth: '90px' }}>{t('trafficOverview.tableHeaders.state')}</th>
                      <th style={{ minWidth: '95px' }}>{language === 'vi' ? 'Vòng đời' : 'Lifecycle'}</th>
                      <th style={{ minWidth: '105px' }}>{t('trafficOverview.tableHeaders.output')}</th>
                      <th style={{ minWidth: '150px' }}>{language === 'vi' ? 'Quan sát cuối (UTC+7)' : 'Last Seen (UTC+7)'}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {flowData.map((flow, index) => {
                      const fkey = getRowFlowKey(flow, index);
                      const stateVal = flow.state || 'UNKNOWN';
                      const isAdded = stateVal === 'ADDED';
                      const lifecycle = flow.lifecycle_state || 'HISTORICAL';
                      const bytesVal = flow.bytes !== undefined && flow.bytes !== null ? flow.bytes : null;
                      const durVal = flow.duration_seconds !== undefined && flow.duration_seconds !== null ? flow.duration_seconds : null;
                      const pktVal = flow.packets !== undefined && flow.packets !== null ? flow.packets : null;
                      const outPort = flow.output_port || (Array.isArray(flow.output_ports) && flow.output_ports.length > 0 ? flow.output_ports.join(', ') : null);
                      return (
                        <tr key={fkey}>
                          <td>
                            <input
                              type="checkbox"
                              aria-label={`Select ${fkey}`}
                              checked={selectedFlowKeys.includes(fkey)}
                              onChange={() => toggleSelectFlow(fkey)}
                            />
                          </td>
                          <td>
                            {flow.source_ip ? (
                              <span className="flow-code-chip">{flow.source_ip}</span>
                            ) : (
                              <span className="dimmed-dash" title={flow.match_criteria || 'No IP match criterion'}>N/A</span>
                            )}
                          </td>
                          <td>
                            {flow.destination_ip ? (
                              <span className="flow-code-chip">{flow.destination_ip}</span>
                            ) : (
                              <span className="dimmed-dash" title={flow.match_criteria || 'No IP match criterion'}>N/A</span>
                            )}
                          </td>
                          <td>
                            <span className="proto-pill">{flow.protocol || 'N/A'}</span>
                          </td>
                          <td className="col-num font-mono">{flow.priority ?? 'N/A'}</td>
                          <td>
                            <span className="app-id-tag app-id-normal">{flow.app_id || 'N/A'}</span>
                          </td>
                          <td>
                            <span className="device-id-chip" title={flow.match_criteria || flow.device_id || ''}>
                              {flow.device_id || 'N/A'}
                            </span>
                          </td>
                          <td className="col-num font-mono">
                            {bytesVal !== null ? Number(bytesVal).toLocaleString() : 'N/A'}
                          </td>
                          <td className="col-num font-mono">
                            {durVal !== null ? `${durVal}s` : 'N/A'}
                          </td>
                          <td className="col-num font-mono">
                            {pktVal !== null ? Number(pktVal).toLocaleString() : 'N/A'}
                          </td>
                          <td>
                            <span className={`state-badge ${isAdded ? 'state-added' : 'state-pending'}`}>
                              {stateVal}
                            </span>
                          </td>
                          <td>
                            <span className={`state-badge ${lifecycle === 'ACTIVE' ? 'state-added' : 'state-pending'}`}>
                              {lifecycle}
                            </span>
                          </td>
                          <td>
                            {outPort ? (
                              <span className={`port-chip ${outPort === 'CONTROLLER' ? 'port-controller' : 'port-normal'}`}>
                                {outPort}
                              </span>
                            ) : (
                              <span className="dimmed-dash">N/A</span>
                            )}
                          </td>
                          <td className="font-mono" style={{ fontSize: 12 }}>
                            {flow.last_seen_utc ? formatVietnamTime(flow.last_seen_utc) : 'N/A'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {flowMeta.pagination && flowMeta.pagination.total_pages > 1 && (
                <div className="topology-controls-bar" style={{ marginTop: 10 }}>
                  <span className="last-updated-text">
                    {language === 'vi'
                      ? `Trang ${flowMeta.pagination.page} / ${flowMeta.pagination.total_pages} (${flowMeta.pagination.total} bản ghi)`
                      : `Page ${flowMeta.pagination.page} of ${flowMeta.pagination.total_pages} (${flowMeta.pagination.total} records)`}
                  </span>
                  <div className="topology-actions-group">
                    <button
                      type="button"
                      className="canvas-tool-btn"
                      disabled={flowPage <= 1}
                      onClick={() => setFlowPage((p) => Math.max(1, p - 1))}
                    >
                      ← {language === 'vi' ? 'Trước' : 'Prev'}
                    </button>
                    <button
                      type="button"
                      className="canvas-tool-btn"
                      disabled={flowPage >= flowMeta.pagination.total_pages}
                      onClick={() => setFlowPage((p) => p + 1)}
                    >
                      {language === 'vi' ? 'Tiếp' : 'Next'} →
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export default TrafficOverview;
