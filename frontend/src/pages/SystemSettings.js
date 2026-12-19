import React, { useState, useEffect } from 'react';
import axios from 'axios';
import {
  API_BASE_URL,
  getApiHeaders,
  getOperatorApiKey,
  isValidIpAddress,
  setOperatorApiKey,
} from '../config/apiConfig';
import { useLanguage } from '../i18n/LanguageContext';
import './SystemSettings.css';

function SystemSettings() {
  const { language, t } = useLanguage();
  const [mode, setMode] = useState('balanced');
  const [sdnControllerIp, setSdnControllerIp] = useState('');
  const [elkIp, setElkIp] = useState('');
  const [honeypotIp, setHoneypotIp] = useState('');
  const [statusMessage, setStatusMessage] = useState('');
  const [healthSummary, setHealthSummary] = useState(null);
  const [copiedJson, setCopiedJson] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [operatorKeyInput, setOperatorKeyInput] = useState('');
  const [hasSessionKey, setHasSessionKey] = useState(() => Boolean(getOperatorApiKey()));

  const handleSaveSessionKey = () => {
    const trimmed = operatorKeyInput.trim();
    if (!trimmed) return;
    setOperatorApiKey(trimmed);
    setOperatorKeyInput('');
    setHasSessionKey(true);
    setStatusMessage(
      language === 'vi'
        ? 'Đã lưu khóa xác thực phiên quản trị vào sessionStorage (không lưu trong mã nguồn hay đĩa).'
        : 'Operator session API key stored in browser sessionStorage (never persisted in bundle or disk).'
    );
  };

  const handleClearSessionKey = () => {
    setOperatorApiKey('');
    setOperatorKeyInput('');
    setHasSessionKey(false);
    setStatusMessage(
      language === 'vi'
        ? 'Đã xóa khóa phiên quản trị.'
        : 'Operator session API key cleared.'
    );
  };

  useEffect(() => {
    axios
      .get(`${API_BASE_URL}/api/get-settings`)
      .then((response) => {
        const settings = response.data?.data || {};
        setMode(settings['Mode'] || 'balanced');
        setSdnControllerIp(settings['SDN Controller IP'] || '');
        setElkIp(settings['ELK IP Address'] || '');
        setHoneypotIp(settings['Honeypot IP Address'] || '');
      })
      .catch(() => {
        setStatusMessage(t('settings.fetchError'));
      });

    axios
      .get(`${API_BASE_URL}/api/health`)
      .then((response) => setHealthSummary(response.data?.config || null))
      .catch(() => setHealthSummary(null));
  }, [language, t]);

  const handleSaveSettings = () => {
    if (
      !isValidIpAddress(sdnControllerIp) ||
      !isValidIpAddress(elkIp) ||
      !isValidIpAddress(honeypotIp)
    ) {
      setStatusMessage(t('settings.validationError'));
      return;
    }

    setIsSaving(true);
    setStatusMessage('');

    const settings = {
      Mode: mode,
      'SDN Controller IP': sdnControllerIp.trim(),
      'ELK IP Address': elkIp.trim(),
      'Honeypot IP Address': honeypotIp.trim(),
    };

    axios
      .post(`${API_BASE_URL}/api/save-settings`, settings, {
        headers: getApiHeaders(),
      })
      .then((response) => {
        setStatusMessage(response.data.message || t('settings.saveSuccess'));
      })
      .catch((error) => {
        setStatusMessage(error.response?.data?.error || t('settings.saveFailed'));
      })
      .finally(() => {
        setIsSaving(false);
      });
  };

  const handleCopyJson = () => {
    if (!healthSummary) return;
    const jsonStr = JSON.stringify(healthSummary, null, 2);
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(jsonStr)
        .then(() => {
          setCopiedJson(true);
          setTimeout(() => setCopiedJson(false), 2500);
        })
        .catch(() => {
          setCopiedJson(false);
        });
    }
  };

  const modeDescriptions = {
    strict: t('settings.strict'),
    balanced: t('settings.balanced'),
    loose: t('settings.loose'),
  };

  return (
    <div className="system-settings">
      <div className="settings-container" data-testid="settings-container">
        {/* Page Header */}
        <div className="settings-header">
          <h2>{t('settings.title')}</h2>
          <p>{t('settings.subtitle')}</p>
        </div>

        {/* Runtime Precedence Notice */}
        <div className="settings-notice-card" role="note" aria-label="Runtime Precedence Notice">
          <span className="notice-icon" aria-hidden="true">ℹ️</span>
          <div>
            <strong>{t('settings.runtimeNoticeLabel')}</strong>{' '}
            {t('settings.runtimeNotice')}
          </div>
        </div>

        {/* Status Message Banner */}
        {statusMessage && (
          <div
            className={`settings-status-banner ${
              statusMessage.toLowerCase().includes('lỗi') ||
              statusMessage.toLowerCase().includes('error') ||
              statusMessage.toLowerCase().includes('thất bại') ||
              statusMessage.toLowerCase().includes('failed') ||
              statusMessage.toLowerCase().includes('unauthorized') ||
              statusMessage.toLowerCase().includes('forbidden')
                ? 'error'
                : 'success'
            }`}
            role="alert"
          >
            {statusMessage}
          </div>
        )}

        {/* 1. Detection Mode */}
        <div className="settings-group">
          <h3>{t('settings.detectionMode')}</h3>
          <p className="card-description">{t('settings.detectionDescription')}</p>

          <div className="detection-mode-options" role="radiogroup" aria-label={t('settings.detectionMode')}>
            {[
              { id: 'strict', badge: 'High Sensitivity' },
              { id: 'balanced', badge: 'Recommended' },
              { id: 'loose', badge: 'Low Sensitivity' },
            ].map(({ id: option, badge }) => (
              <label
                key={option}
                htmlFor={`mode-${option}`}
                className={`mode-option-card ${mode === option ? 'selected' : ''}`}
              >
                <input
                  type="radio"
                  id={`mode-${option}`}
                  name="mode"
                  value={option}
                  checked={mode === option}
                  onChange={(e) => setMode(e.target.value)}
                />
                <div className="mode-label-wrap">
                  <span className="mode-title">
                    {option.charAt(0).toUpperCase() + option.slice(1)}
                  </span>
                  <span className="mode-badge">{badge}</span>
                </div>
              </label>
            ))}
          </div>

          <div className="mode-description-box">
            <strong>{t('settings.selectedModeDesc')}</strong> {modeDescriptions[mode]}
          </div>
        </div>

        {/* 2. Application Variables */}
        <div className="settings-group">
          <h3>{t('settings.appVariables')}</h3>
          <p className="card-description">
            {language === 'vi'
              ? 'Cấu hình địa chỉ IP các thành phần hạ tầng SDN, hệ thống SIEM và máy chủ Honeypot'
              : 'Configure network endpoints for SDN Controller, SIEM infrastructure, and Honeypot hosts'}
          </p>

          <div className="settings-form-grid">
            {[
              {
                label: t('settings.controllerIp'),
                id: 'sdn-ctrl-ip',
                value: sdnControllerIp,
                set: setSdnControllerIp,
                placeholder: '127.0.0.1',
                hint: 'ONOS REST API (Default port: 8181)',
              },
              {
                label: t('settings.siemIp'),
                id: 'siem-ip',
                value: elkIp,
                set: setElkIp,
                placeholder: '127.0.0.1',
                hint: 'Elasticsearch Cluster (Default port: 9200)',
              },
              {
                label: t('settings.honeypotIp'),
                id: 'honeypot-ip',
                value: honeypotIp,
                set: setHoneypotIp,
                placeholder: '10.0.0.6',
                hint: 'Internal Honeypot / Decoy host',
              },
            ].map(({ label, id, value, set, placeholder, hint }) => (
              <div className="form-field" key={id}>
                <label htmlFor={id}>{label}</label>
                <input
                  type="text"
                  id={id}
                  value={value}
                  onChange={(e) => set(e.target.value)}
                  placeholder={placeholder}
                />
                <span className="field-hint">{hint}</span>
              </div>
            ))}
          </div>

          <div className="settings-actions">
            <button
              type="button"
              className="btn-save-settings"
              onClick={handleSaveSettings}
              disabled={isSaving}
            >
              {isSaving ? t('settings.saving') : t('settings.btnSave')}
            </button>
          </div>
        </div>

        {/* 2b. Operator Session Authentication (Runtime sessionStorage only) */}
        <div className="settings-group" data-testid="operator-auth-panel">
          <h3>
            {language === 'vi'
              ? 'Xác thực phiên quản trị (X-SDNFlow-API-Key)'
              : 'Operator Session Authentication (X-SDNFlow-API-Key)'}
          </h3>
          <p className="card-description">
            {language === 'vi'
              ? 'Mọi thao tác thay đổi cấu hình, xóa lịch sử SQLite hoặc thực thi luật ONOS yêu cầu khóa xác thực hợp lệ ở backend (fail-closed). Khóa chỉ lưu tạm trong sessionStorage của tab trình duyệt hiện tại.'
              : 'All mutating actions (settings updates, SQLite history deletion, live ONOS enforcement) require a verified backend API key (fail-closed). Stored only in browser sessionStorage for the current tab.'}
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
            <input
              type="password"
              id="operator-session-api-key"
              aria-label="Operator Session API Key"
              autoComplete="off"
              value={operatorKeyInput}
              onChange={(e) => setOperatorKeyInput(e.target.value)}
              placeholder={
                language === 'vi'
                  ? 'Nhập SDNFLOW_API_KEY cho phiên hiện tại...'
                  : 'Enter SDNFLOW_API_KEY for current session...'
              }
              style={{ flex: '1 1 260px', padding: '8px 10px', borderRadius: 6, border: '1px solid var(--border-color)' }}
            />
            <button
              type="button"
              className="btn-save-settings"
              onClick={handleSaveSessionKey}
              disabled={!operatorKeyInput.trim()}
            >
              {language === 'vi' ? 'Kích hoạt khóa phiên' : 'Set Session Key'}
            </button>
            {hasSessionKey && (
              <button
                type="button"
                className="btn-copy-json"
                onClick={handleClearSessionKey}
              >
                {language === 'vi' ? 'Xóa khóa phiên' : 'Clear Session Key'}
              </button>
            )}
            <span
              data-testid="session-key-status"
              style={{ fontSize: 12.5, fontWeight: 600, color: hasSessionKey ? '#059669' : '#64748b' }}
            >
              {hasSessionKey
                ? language === 'vi'
                  ? '● Khóa phiên đang hoạt động'
                  : '● Session Key Active'
                : language === 'vi'
                  ? '○ Chưa đặt khóa phiên'
                  : '○ No Session Key Set'}
            </span>
          </div>
        </div>

        {/* 3. Effective Runtime Configuration & Safety Gate */}
        {healthSummary && (
          <div className="settings-group">
            <div className="runtime-header-row">
              <div>
                <h3>{t('settings.runtimeSummaryTitle')}</h3>
                <p className="card-description" style={{ marginBottom: 0 }}>
                  {t('settings.runtimeNoticeSub')}
                </p>
              </div>
              <button
                type="button"
                className="btn-copy-json"
                onClick={handleCopyJson}
                title="Copy active configuration JSON"
              >
                {copiedJson ? `✓ ${t('settings.copied')}` : `📋 ${t('settings.copyJson')}`}
              </button>
            </div>

            <pre className="settings-code-viewer" data-testid="runtime-config-viewer">
              {JSON.stringify(healthSummary, null, 2)}
            </pre>

            <div className="safety-gate-notice">
              <span className="safety-icon" aria-hidden="true">🛡️</span>
              <div>
                <strong>{t('settings.safetyGateTitle')}:</strong> {t('settings.safetyGateDesc')}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default SystemSettings;
