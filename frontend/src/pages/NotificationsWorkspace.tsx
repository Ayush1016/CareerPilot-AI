import React, { useCallback, useEffect, useState } from 'react';
import { Bell, CheckCheck, Loader2, Play, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { ErrorBanner } from '../components/ErrorBanner';
import type { WorkspaceId } from '../types';

const API = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8765').replace(/\/$/, '');

interface Props {
  onNavigate: (ws: WorkspaceId) => void;
  initialTab?: 'alerts' | 'settings';
}

interface CompanyBoardItem {
  id: number;
  provider: 'greenhouse' | 'lever' | 'ashby';
  board_slug: string;
  company_name: string;
  enabled: boolean;
  created_at: string;
}

const healthBadgeClass = (status: string): string => {
  if (status === 'healthy' || status === 'working') return 'badge-success';
  if (status === 'missing_credentials' || status === 'rate_limited' || status === 'degraded') return 'badge-warning';
  if (status === 'access_denied' || status === 'error') return 'badge-danger';
  return 'badge-neutral';
};

export const NotificationsWorkspace: React.FC<Props> = ({ onNavigate, initialTab = 'alerts' }) => {
  const [tab, setTab] = useState(initialTab);
  const [notifications, setNotifications] = useState<Array<any>>([]);
  const [prefs, setPrefs] = useState<any | null>(null);
  const [digest, setDigest] = useState<any | null>(null);
  const [scheduler, setScheduler] = useState<any | null>(null);
  const [boards, setBoards] = useState<CompanyBoardItem[]>([]);
  const [newBoardProvider, setNewBoardProvider] = useState<'greenhouse' | 'lever' | 'ashby'>('greenhouse');
  const [newBoardSlug, setNewBoardSlug] = useState('');
  const [newBoardName, setNewBoardName] = useState('');
  const [auditLogs, setAuditLogs] = useState<Array<any>>([]);
  const [loading, setLoading] = useState(true);
  const [runningCycle, setRunningCycle] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [n, p, d, s, a, b] = await Promise.all([
        fetch(`${API}/api/intelligence/notifications`).then((r) => r.json()),
        fetch(`${API}/api/intelligence/notifications/preferences`).then((r) => r.json()),
        fetch(`${API}/api/intelligence/notifications/digest-preview`).then((r) => r.json()),
        fetch(`${API}/api/intelligence/scheduler/status`).then((r) => r.json()),
        fetch(`${API}/api/intelligence/audit-logs`).then((r) => r.json()),
        fetch(`${API}/api/intelligence/boards`).then((r) => r.json()),
      ]);
      setNotifications(Array.isArray(n) ? n : []);
      setPrefs(p);
      setDigest(d);
      setScheduler(s);
      setAuditLogs(Array.isArray(a) ? a : []);
      setBoards(Array.isArray(b) ? b : []);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const savePrefs = async (patch: Record<string, unknown>) => {
    try {
      const updated = await fetch(`${API}/api/intelligence/notifications/preferences`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      }).then((r) => r.json());
      setPrefs(updated);
      setStatusMsg('Notification preferences saved.');
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const toggleScheduler = async (enabled: boolean, intervalHours: number) => {
    try {
      const updated = await fetch(`${API}/api/intelligence/scheduler/config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled, interval_hours: intervalHours }),
      }).then((r) => r.json());
      setScheduler(updated);
      setStatusMsg(`Scheduled refresh ${enabled ? 'enabled' : 'paused'} (every ${intervalHours}h).`);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const runNow = async () => {
    setRunningCycle(true);
    setError(null);
    try {
      const res = await fetch(`${API}/api/intelligence/scheduler/run?search_mode=india`, { method: 'POST' }).then((r) => r.json());
      if (res.status === 'skipped_concurrent') {
        setStatusMsg('An ingestion cycle is already running — concurrent run skipped.');
      } else {
        setStatusMsg(
          `Ingestion complete: ${res.new_jobs} new, ${res.updated_jobs || 0} updated, ${res.duplicates_skipped} duplicates merged, ${res.expired_marked} expired.`
        );
      }
      await loadAll();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRunningCycle(false);
    }
  };

  const addBoard = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newBoardSlug.trim()) return;
    setError(null);
    try {
      const res = await fetch(`${API}/api/intelligence/boards`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          provider: newBoardProvider,
          board_slug: newBoardSlug.trim(),
          company_name: newBoardName.trim() || undefined,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'Could not add company board.');
      }
      setNewBoardSlug('');
      setNewBoardName('');
      setStatusMsg(`Added ${newBoardProvider} board "${newBoardSlug.trim()}".`);
      await loadAll();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const toggleBoard = async (b: CompanyBoardItem) => {
    try {
      await fetch(`${API}/api/intelligence/boards/${b.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: !b.enabled }),
      });
      await loadAll();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const deleteBoard = async (b: CompanyBoardItem) => {
    try {
      await fetch(`${API}/api/intelligence/boards/${b.id}`, { method: 'DELETE' });
      setStatusMsg(`Removed ${b.provider} board "${b.board_slug}".`);
      await loadAll();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {statusMsg && <div className="alert alert-info">{statusMsg}</div>}

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
        <div className="segmented-tabs">
          <button type="button" className={`seg-tab ${tab === 'alerts' ? 'active' : ''}`} onClick={() => setTab('alerts')}>
            Notifications ({notifications.filter((n) => !n.is_read).length} unread)
          </button>
          <button type="button" className={`seg-tab ${tab === 'settings' ? 'active' : ''}`} onClick={() => setTab('settings')}>
            Settings &amp; Scheduler
          </button>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadAll}>
            <RefreshCw size={14} /> Refresh
          </button>
          {tab === 'alerts' && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={async () => {
                await fetch(`${API}/api/intelligence/notifications/read-all`, { method: 'POST' });
                await loadAll();
              }}
            >
              <CheckCheck size={14} /> Mark all read
            </button>
          )}
        </div>
      </div>

      {loading ? (
        <div className="card" style={{ textAlign: 'center', padding: 48 }}><Loader2 className="spin" /></div>
      ) : tab === 'alerts' ? (
        <div className="grid-2">
          <div className="card">
            <h3 className="card-title" style={{ marginBottom: 12 }}>In-App Alerts</h3>
            {notifications.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {notifications.map((n) => (
                  <div
                    key={n.id}
                    className="surface-well"
                    style={{ opacity: n.is_read ? 0.72 : 1, borderColor: n.is_read ? undefined : 'var(--accent-border)' }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, marginBottom: 4 }}>
                      <strong style={{ fontSize: '0.86rem' }}>{n.title}</strong>
                      <span className="badge badge-neutral">{n.kind}</span>
                    </div>
                    <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{n.body}</p>
                    <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => onNavigate(n.link_workspace as WorkspaceId)}>
                        Open
                      </button>
                      {!n.is_read && (
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={async () => {
                            await fetch(`${API}/api/intelligence/notifications/${n.id}/read`, { method: 'POST' });
                            await loadAll();
                          }}
                        >
                          Mark read
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div style={{ color: 'var(--text-muted)', fontSize: '0.85rem', display: 'flex', gap: 8, alignItems: 'center' }}>
                <Bell size={16} /> No alerts right now. High-match jobs, expired saved roles, and follow-ups appear here automatically.
              </div>
            )}
          </div>

          <div className="card">
            <h3 className="card-title" style={{ marginBottom: 6 }}>Daily Digest Preview</h3>
            <p className="card-description" style={{ marginBottom: 12 }}>{digest?.delivery_note}</p>
            {digest && (
              <div className="surface-well" style={{ fontSize: '0.82rem' }}>
                <div><strong>Subject:</strong> {digest.subject}</div>
                <div style={{ marginTop: 4 }}><strong>Frequency:</strong> {digest.frequency} · <strong>Quiet Hours:</strong> {digest.quiet_hours}</div>
                <ul className="clean-list" style={{ marginTop: 10 }}>
                  {(digest.items || []).slice(0, 6).map((item: any) => (
                    <li key={item.id}><span>•</span><span><strong>{item.title}:</strong> {item.body}</span></li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          {prefs && (
            <div className="card">
              <h3 className="card-title" style={{ marginBottom: 12 }}>Notification Preferences &amp; Quiet Hours</h3>
              <div className="grid-3" style={{ gap: 12 }}>
                <div>
                  <label className="form-label">Min Match Alert Score (%)</label>
                  <input
                    className="input"
                    type="number"
                    min={0}
                    max={100}
                    defaultValue={prefs.min_match_alert_score}
                    onBlur={(e) => void savePrefs({ min_match_alert_score: Number(e.target.value) })}
                  />
                </div>
                <div>
                  <label className="form-label">Quiet Hours Start</label>
                  <input
                    className="input"
                    type="time"
                    defaultValue={prefs.quiet_hours_start}
                    onBlur={(e) => void savePrefs({ quiet_hours_start: e.target.value })}
                  />
                </div>
                <div>
                  <label className="form-label">Quiet Hours End</label>
                  <input
                    className="input"
                    type="time"
                    defaultValue={prefs.quiet_hours_end}
                    onBlur={(e) => void savePrefs({ quiet_hours_end: e.target.value })}
                  />
                </div>
              </div>
              <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap', marginTop: 14, fontSize: '0.84rem' }}>
                <label><input type="checkbox" checked={prefs.expiry_alerts_enabled} onChange={(e) => void savePrefs({ expiry_alerts_enabled: e.target.checked })} /> Saved-job expiry alerts</label>
                <label><input type="checkbox" checked={prefs.followup_reminders_enabled} onChange={(e) => void savePrefs({ followup_reminders_enabled: e.target.checked })} /> Follow-up reminders</label>
                <label><input type="checkbox" checked={prefs.interview_reminders_enabled} onChange={(e) => void savePrefs({ interview_reminders_enabled: e.target.checked })} /> Interview reminders</label>
              </div>
            </div>
          )}

          {scheduler && (
            <div className="card">
              <div className="card-header" style={{ flexWrap: 'wrap' }}>
                <div>
                  <h3 className="card-title">Automated Job Ingestion Scheduler</h3>
                  <p className="card-description">{scheduler.scheduler_engine}</p>
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                  <select
                    className="select"
                    style={{ width: 120, padding: '6px 8px', fontSize: '0.8rem' }}
                    value={scheduler.interval_hours}
                    onChange={(e) => void toggleScheduler(scheduler.enabled, Number(e.target.value))}
                    aria-label="Scheduler refresh interval"
                  >
                    <option value={1}>Every 1h</option>
                    <option value={3}>Every 3h</option>
                    <option value={6}>Every 6h</option>
                    <option value={12}>Every 12h</option>
                    <option value={24}>Every 24h</option>
                  </select>
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => void toggleScheduler(!scheduler.enabled, scheduler.interval_hours)}>
                    {scheduler.enabled ? 'Pause Auto-Refresh' : `Enable Auto-Refresh (${scheduler.interval_hours}h)`}
                  </button>
                  <button type="button" className="btn btn-primary btn-sm" disabled={runningCycle || scheduler.is_running} onClick={() => void runNow()}>
                    {runningCycle || scheduler.is_running ? <Loader2 size={14} className="spin" /> : <Play size={14} />} Run Ingestion Now
                  </button>
                </div>
              </div>
              <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginBottom: 12, display: 'flex', flexWrap: 'wrap', gap: 14 }}>
                <span>Status: <strong>{scheduler.is_running ? 'Running' : scheduler.enabled ? 'Active' : 'Paused (Manual Mode)'}</strong></span>
                <span>Interval: <strong>Every {scheduler.interval_hours}h</strong></span>
                {scheduler.last_run_at && <span>Last Run: <strong>{new Date(scheduler.last_run_at).toLocaleString()}</strong></span>}
                {scheduler.next_run_at && scheduler.enabled && <span>Next Run: <strong>{new Date(scheduler.next_run_at).toLocaleString()}</strong></span>}
              </div>
              {(scheduler.source_health || []).length > 0 ? (
                <div style={{ overflowX: 'auto' }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Source</th>
                        <th>Status</th>
                        <th>Credential / Rate</th>
                        <th>Fetched</th>
                        <th>New</th>
                        <th>Updated</th>
                        <th>Dups</th>
                        <th>Reqs Today</th>
                        <th>Failures</th>
                      </tr>
                    </thead>
                    <tbody>
                      {scheduler.source_health.map((h: any) => (
                        <tr key={h.source_id}>
                          <td style={{ fontWeight: 600 }}>
                            {h.name}
                            {h.status_detail && (
                              <div style={{ fontSize: '0.72rem', fontWeight: 400, color: 'var(--text-muted)' }}>
                                {h.status_detail}
                              </div>
                            )}
                          </td>
                          <td><span className={`badge ${healthBadgeClass(h.status)}`}>{h.status}</span></td>
                          <td style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
                            {h.credential_status || 'configured'} · {h.rate_limit_status || 'ok'}
                          </td>
                          <td className="mono">{h.jobs_fetched_last_run}</td>
                          <td className="mono">{h.new_jobs_last_run ?? 0}</td>
                          <td className="mono">{h.updated_jobs_last_run ?? 0}</td>
                          <td className="mono">{h.duplicates_last_run ?? 0}</td>
                          <td className="mono">{h.requests_used_today ?? 0}</td>
                          <td className="mono">{h.consecutive_failures}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                  No ingestion cycle has run yet. Click &ldquo;Run Ingestion Now&rdquo; to populate source health metrics.
                </p>
              )}
            </div>
          )}

          {/* Configurable Company Career Boards (Greenhouse / Lever / Ashby) */}
          <div className="card">
            <h3 className="card-title" style={{ marginBottom: 4 }}>Company Career Boards (Greenhouse / Lever / Ashby)</h3>
            <p className="card-description" style={{ marginBottom: 12 }}>
              Add or remove public ATS company board slugs without editing code. Disabled boards are skipped during ingestion.
            </p>
            <form onSubmit={addBoard} style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 14 }}>
              <select
                className="select"
                style={{ width: 150 }}
                value={newBoardProvider}
                onChange={(e) => setNewBoardProvider(e.target.value as 'greenhouse' | 'lever' | 'ashby')}
              >
                <option value="greenhouse">Greenhouse</option>
                <option value="lever">Lever</option>
                <option value="ashby">Ashby</option>
              </select>
              <input
                className="input"
                style={{ flex: 1, minWidth: 160 }}
                placeholder="Board slug (e.g. ramp, linear, stripe)"
                value={newBoardSlug}
                onChange={(e) => setNewBoardSlug(e.target.value)}
              />
              <input
                className="input"
                style={{ flex: 1, minWidth: 160 }}
                placeholder="Company name (optional)"
                value={newBoardName}
                onChange={(e) => setNewBoardName(e.target.value)}
              />
              <button type="submit" className="btn btn-primary btn-sm">
                <Plus size={14} /> Add Board
              </button>
            </form>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {boards.map((b) => (
                <div
                  key={b.id}
                  className="surface-well"
                  style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 10px', opacity: b.enabled ? 1 : 0.6 }}
                >
                  <input
                    type="checkbox"
                    checked={b.enabled}
                    onChange={() => void toggleBoard(b)}
                    aria-label={`Toggle ${b.company_name}`}
                  />
                  <span style={{ fontSize: '0.82rem', fontWeight: 600 }}>{b.company_name}</span>
                  <span className="badge badge-neutral" style={{ fontSize: '0.68rem' }}>{b.provider}</span>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    style={{ padding: 2 }}
                    onClick={() => void deleteBoard(b)}
                    aria-label={`Delete ${b.company_name}`}
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="card">
            <h3 className="card-title" style={{ marginBottom: 10 }}>Recent Audit Logs</h3>
            {auditLogs.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: '0.8rem' }}>
                {auditLogs.slice(0, 12).map((log) => (
                  <div key={log.id} className="surface-well" style={{ padding: '8px 12px' }}>
                    <strong>{log.action}</strong> ({log.entity_type}{log.entity_id ? ` #${log.entity_id}` : ''}) — {log.detail}
                  </div>
                ))}
              </div>
            ) : (
              <p style={{ fontSize: '0.83rem', color: 'var(--text-muted)' }}>No audit entries recorded yet.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
