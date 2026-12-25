import React, { useEffect, useState } from 'react';
import {
  Calendar,
  ExternalLink,
  Kanban,
  Loader2,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/ErrorBanner';
import type { ApplicationStatus, JobApplication, SmartTrackerAnalytics } from '../types';

const STATUSES: ApplicationStatus[] = [
  'Discovered',
  'Shortlisted',
  'Ready to Apply',
  'Applied',
  'Assessment',
  'Interview',
  'Rejected',
  'Offer Received',
];

const INTERVIEW_STAGES = [
  'Not Scheduled',
  'Recruiter Screen',
  'Online Assessment',
  'Technical Round 1',
  'System Design / Round 2',
  'Hiring Manager / HR',
  'Final Loop',
  'Completed',
];

export const ApplicationTrackerWorkspace: React.FC = () => {
  const [applications, setApplications] = useState<JobApplication[]>([]);
  const [analytics, setAnalytics] = useState<SmartTrackerAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<'All' | ApplicationStatus>('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [showAddModal, setShowAddModal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<Error | string | null>(null);

  // Add Application Form states
  const [companyName, setCompanyName] = useState('');
  const [roleTitle, setRoleTitle] = useState('');
  const [platform, setPlatform] = useState('LinkedIn');
  const [status, setStatus] = useState<ApplicationStatus>('Shortlisted');
  const [interviewStatus, setInterviewStatus] = useState('Not Scheduled');
  const [location, setLocation] = useState('');
  const [salaryRange, setSalaryRange] = useState('');
  const [jobUrl, setJobUrl] = useState('');
  const [matchScore, setMatchScore] = useState('');
  const [resumeVersionUsed, setResumeVersionUsed] = useState('');
  const [appliedDate, setAppliedDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [followUpDate, setFollowUpDate] = useState('');
  const [notes, setNotes] = useState('');

  const loadData = async () => {
    setLoading(true);
    try {
      const [list, stats] = await Promise.all([
        api.listApplications(),
        api.getApplicationAnalytics(),
      ]);
      setApplications(list);
      setAnalytics(stats);
    } catch (err) {
      setError(err as Error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const refreshAnalyticsOnly = async () => {
    try {
      const stats = await api.getApplicationAnalytics();
      setAnalytics(stats);
    } catch {
      // Ignore silent refresh issue
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyName.trim() || !roleTitle.trim()) {
      setError('Company name and job title are required.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.createApplication({
        company_name: companyName.trim(),
        role_title: roleTitle.trim(),
        status,
        platform,
        interview_status: interviewStatus,
        location: location.trim() || undefined,
        salary_range: salaryRange.trim() || undefined,
        job_url: jobUrl.trim() || undefined,
        match_score: matchScore !== '' ? Number(matchScore) : undefined,
        resume_version_used: resumeVersionUsed.trim() || undefined,
        applied_date: appliedDate || undefined,
        follow_up_date: followUpDate || undefined,
        notes: notes.trim() || undefined,
      });
      setCompanyName('');
      setRoleTitle('');
      setLocation('');
      setSalaryRange('');
      setJobUrl('');
      setMatchScore('');
      setResumeVersionUsed('');
      setFollowUpDate('');
      setNotes('');
      setShowAddModal(false);
      await loadData();
    } catch (err) {
      setError(err as Error);
    } finally {
      setSaving(false);
    }
  };

  const handleFieldUpdate = async (
    id: number,
    patch: Parameters<typeof api.updateApplication>[1]
  ) => {
    setError(null);
    try {
      const updated = await api.updateApplication(id, patch);
      setApplications((prev) => prev.map((a) => (a.id === id ? updated : a)));
      await refreshAnalyticsOnly();
    } catch (err) {
      setError(err as Error);
    }
  };

  const handleDelete = async (id: number) => {
    setError(null);
    try {
      await api.deleteApplication(id);
      setApplications((prev) => prev.filter((a) => a.id !== id));
      await refreshAnalyticsOnly();
    } catch (err) {
      setError(err as Error);
    }
  };

  const visibleApps = applications.filter((a) => {
    const matchesStatus = statusFilter === 'All' || a.status === statusFilter;
    const q = searchQuery.trim().toLowerCase();
    const matchesQuery =
      !q ||
      a.company_name.toLowerCase().includes(q) ||
      a.role_title.toLowerCase().includes(q) ||
      (a.platform || '').toLowerCase().includes(q) ||
      (a.location || '').toLowerCase().includes(q);
    return matchesStatus && matchesQuery;
  });

  const statusBadgeClass = (s: string) => {
    if (s === 'Offer Received') return 'badge-success';
    if (s === 'Interview' || s === 'Assessment') return 'badge-brand';
    if (s === 'Rejected') return 'badge-danger';
    if (s === 'Applied' || s === 'Ready to Apply') return 'badge-warning';
    return 'badge-neutral';
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {/* Real Database-Backed Analytics KPIs */}
      <div className="grid-4">
        <div className="stat-card">
          <div className="stat-label">Total Tracked Roles</div>
          <div className="stat-value">{analytics?.total_tracked ?? 0}</div>
          <div className="stat-meta">
            Avg Match Score:{' '}
            <strong>
              {analytics?.avg_match_score !== null && analytics?.avg_match_score !== undefined
                ? `${analytics.avg_match_score}%`
                : '—'}
            </strong>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-label">Applied &amp; Active Pipeline</div>
          <div className="stat-value">{analytics?.applied_or_beyond_count ?? 0}</div>
          <div className="stat-meta">
            Platforms:{' '}
            {analytics && Object.keys(analytics.by_platform).length > 0
              ? Object.entries(analytics.by_platform)
                  .map(([p, c]) => `${p} (${c})`)
                  .slice(0, 3)
                  .join(', ')
              : 'None yet'}
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-label">Interviews &amp; Offers</div>
          <div className="stat-value">{analytics?.interview_or_offer_count ?? 0}</div>
          <div className="stat-meta">
            Offers Received: <strong>{analytics?.offers_count ?? 0}</strong>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-label">Upcoming Follow-Ups</div>
          <div className="stat-value">{analytics?.upcoming_follow_ups_count ?? 0}</div>
          <div className="stat-meta">Scheduled follow-up reminders</div>
        </div>
      </div>

      {/* Stage Filter Tabs & Search Toolbar */}
      <div className="card" style={{ padding: '16px 20px' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 14,
          }}
        >
          <div className="segmented-tabs" style={{ flexWrap: 'wrap' }}>
            {(['All', ...STATUSES] as const).map((tab) => {
              const count =
                tab === 'All'
                  ? applications.length
                  : applications.filter((a) => a.status === tab).length;
              return (
                <button
                  key={tab}
                  type="button"
                  className={`seg-tab ${statusFilter === tab ? 'active' : ''}`}
                  onClick={() => setStatusFilter(tab)}
                >
                  {tab} ({count})
                </button>
              );
            })}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div style={{ position: 'relative' }}>
              <Search
                size={15}
                color="var(--text-muted)"
                style={{
                  position: 'absolute',
                  left: 10,
                  top: '50%',
                  transform: 'translateY(-50%)',
                }}
              />
              <input
                className="input"
                style={{ paddingLeft: 32, width: 220 }}
                type="text"
                placeholder="Search company, role, platform..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>

            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setShowAddModal(true)}
            >
              <Plus size={16} /> Add Application
            </button>
          </div>
        </div>
      </div>

      {/* Smart Tracker Table */}
      {loading ? (
        <div className="card" style={{ textAlign: 'center', padding: 48 }}>
          <Loader2 size={26} className="spin" color="var(--brand-600)" />
        </div>
      ) : visibleApps.length > 0 ? (
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <div style={{ overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Company, Role &amp; Platform</th>
                  <th>Match</th>
                  <th>Application Status</th>
                  <th>Interview Status</th>
                  <th>Resume Version Used</th>
                  <th>Applied / Follow-Up</th>
                  <th>Notes</th>
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {visibleApps.map((appItem) => (
                  <tr key={appItem.id}>
                    <td>
                      <div style={{ fontWeight: 700, color: 'var(--text-primary)' }}>
                        {appItem.role_title}
                      </div>
                      <div
                        style={{
                          fontSize: '0.8rem',
                          color: 'var(--text-muted)',
                          display: 'flex',
                          alignItems: 'center',
                          gap: 6,
                          flexWrap: 'wrap',
                          marginTop: 2,
                        }}
                      >
                        <span>{appItem.company_name}</span>
                        <span className="badge badge-neutral">
                          {appItem.platform || 'Manual'}
                        </span>
                        {appItem.job_url && (
                          <a
                            href={appItem.job_url}
                            target="_blank"
                            rel="noreferrer"
                            style={{ color: 'var(--brand-600)', display: 'inline-flex' }}
                            aria-label="Open job posting"
                          >
                            <ExternalLink size={13} />
                          </a>
                        )}
                      </div>
                      {(appItem.location || appItem.salary_range) && (
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                          {[appItem.location, appItem.salary_range].filter(Boolean).join(' • ')}
                        </div>
                      )}
                    </td>

                    <td>
                      {appItem.match_score !== null ? (
                        <span
                          className={`badge ${
                            appItem.match_score >= 80 ? 'badge-success' : 'badge-brand'
                          }`}
                        >
                          {appItem.match_score}%
                        </span>
                      ) : (
                        <span style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>—</span>
                      )}
                    </td>

                    <td>
                      <select
                        className="select"
                        style={{ width: 150, padding: '5px 8px', fontSize: '0.79rem' }}
                        value={appItem.status}
                        onChange={(e) =>
                          handleFieldUpdate(appItem.id, {
                            status: e.target.value as ApplicationStatus,
                          })
                        }
                        aria-label={`Status for ${appItem.company_name}`}
                      >
                        {STATUSES.map((s) => (
                          <option key={s} value={s}>
                            {s}
                          </option>
                        ))}
                      </select>
                      <div style={{ marginTop: 4 }}>
                        <span className={`badge ${statusBadgeClass(appItem.status)}`}>
                          {appItem.status}
                        </span>
                      </div>
                    </td>

                    <td>
                      <select
                        className="select"
                        style={{ width: 160, padding: '5px 8px', fontSize: '0.79rem' }}
                        value={appItem.interview_status || 'Not Scheduled'}
                        onChange={(e) =>
                          handleFieldUpdate(appItem.id, { interview_status: e.target.value })
                        }
                        aria-label={`Interview status for ${appItem.company_name}`}
                      >
                        {INTERVIEW_STAGES.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </td>

                    <td style={{ fontSize: '0.79rem', maxWidth: 190 }}>
                      <div>{appItem.resume_version_used || 'Standard Resume'}</div>
                      {appItem.confirmation_id && (
                        <div style={{ fontSize: '0.72rem', color: 'var(--emerald-600)' }}>
                          Ref: {appItem.confirmation_id}
                        </div>
                      )}
                    </td>

                    <td style={{ fontSize: '0.79rem' }}>
                      <div>
                        <strong>Applied:</strong> {appItem.applied_date || '—'}
                      </div>
                      <div
                        style={{
                          marginTop: 4,
                          display: 'flex',
                          alignItems: 'center',
                          gap: 4,
                        }}
                      >
                        <Calendar size={12} color="var(--text-muted)" />
                        <input
                          type="date"
                          className="input"
                          style={{ padding: '2px 6px', fontSize: '0.75rem', width: 126 }}
                          value={appItem.follow_up_date || ''}
                          onChange={(e) =>
                            handleFieldUpdate(appItem.id, {
                              follow_up_date: e.target.value || null,
                            })
                          }
                          title="Follow-up Date"
                        />
                      </div>
                    </td>

                    <td
                      style={{
                        maxWidth: 210,
                        fontSize: '0.79rem',
                        color: 'var(--text-secondary)',
                      }}
                    >
                      {appItem.notes || '—'}
                    </td>

                    <td style={{ textAlign: 'right' }}>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => handleDelete(appItem.id)}
                        aria-label={`Delete ${appItem.role_title} at ${appItem.company_name}`}
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="empty-state">
          <div className="empty-icon">
            <Kanban size={24} />
          </div>
          <h3 style={{ fontSize: '1.05rem', fontWeight: 700, marginBottom: 6 }}>
            No Job Applications in This Stage
          </h3>
          <p
            style={{
              fontSize: '0.87rem',
              color: 'var(--text-muted)',
              maxWidth: 460,
              margin: '0 auto 16px',
            }}
          >
            Track company, platform, compatibility score, tailored resume version used, interview
            rounds, and follow-up dates across all 8 career stages.
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setShowAddModal(true)}
          >
            <Plus size={16} /> Track Application
          </button>
        </div>
      )}

      {/* Add Application Modal */}
      {showAddModal && (
        <div className="modal-backdrop" onClick={() => setShowAddModal(false)}>
          <form
            className="modal-panel"
            style={{ maxWidth: 660 }}
            onClick={(e) => e.stopPropagation()}
            onSubmit={handleCreate}
          >
            <div className="card-header">
              <div>
                <h3 className="card-title">Add Smart Application Record</h3>
                <p className="card-description">
                  Track role details, platform, resume version, interview stage, and follow-up date
                </p>
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setShowAddModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            <div className="grid-3" style={{ gap: 12 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="app-company">
                  Company Name *
                </label>
                <input
                  id="app-company"
                  className="input"
                  type="text"
                  required
                  placeholder="e.g. Stripe"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="app-role">
                  Job Title *
                </label>
                <input
                  id="app-role"
                  className="input"
                  type="text"
                  required
                  placeholder="e.g. Senior AI Engineer"
                  value={roleTitle}
                  onChange={(e) => setRoleTitle(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="app-platform">
                  Platform
                </label>
                <select
                  id="app-platform"
                  className="select"
                  value={platform}
                  onChange={(e) => setPlatform(e.target.value)}
                >
                  <option value="LinkedIn">LinkedIn</option>
                  <option value="Naukri">Naukri</option>
                  <option value="Remotive">Remotive</option>
                  <option value="Arbeitnow">Arbeitnow</option>
                  <option value="The Muse">The Muse</option>
                  <option value="Greenhouse">Greenhouse</option>
                  <option value="Lever">Lever</option>
                  <option value="Manual">Company Website / Direct</option>
                </select>
              </div>
            </div>

            <div className="grid-3" style={{ gap: 12 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="app-status">
                  Application Status
                </label>
                <select
                  id="app-status"
                  className="select"
                  value={status}
                  onChange={(e) => setStatus(e.target.value as ApplicationStatus)}
                >
                  {STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="app-int-status">
                  Interview Status
                </label>
                <select
                  id="app-int-status"
                  className="select"
                  value={interviewStatus}
                  onChange={(e) => setInterviewStatus(e.target.value)}
                >
                  {INTERVIEW_STAGES.map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="app-score">
                  Match Score (0–100%)
                </label>
                <input
                  id="app-score"
                  className="input"
                  type="number"
                  min={0}
                  max={100}
                  placeholder="85"
                  value={matchScore}
                  onChange={(e) => setMatchScore(e.target.value)}
                />
              </div>
            </div>

            <div className="grid-2" style={{ gap: 12 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="app-date">
                  Applied Date
                </label>
                <input
                  id="app-date"
                  className="input"
                  type="date"
                  value={appliedDate}
                  onChange={(e) => setAppliedDate(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="app-followup">
                  Follow-Up Date
                </label>
                <input
                  id="app-followup"
                  className="input"
                  type="date"
                  value={followUpDate}
                  onChange={(e) => setFollowUpDate(e.target.value)}
                />
              </div>
            </div>

            <div className="grid-2" style={{ gap: 12 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="app-resume-ver">
                  Resume Version Used
                </label>
                <input
                  id="app-resume-ver"
                  className="input"
                  type="text"
                  placeholder="e.g. Tailored_Stripe_Senior_AI_v2.pdf"
                  value={resumeVersionUsed}
                  onChange={(e) => setResumeVersionUsed(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="app-loc">
                  Location / Compensation
                </label>
                <input
                  id="app-loc"
                  className="input"
                  type="text"
                  placeholder="e.g. Bengaluru • ₹35 LPA"
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                />
              </div>
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="app-url">
                Job URL
              </label>
              <input
                id="app-url"
                className="input"
                type="url"
                placeholder="https://..."
                value={jobUrl}
                onChange={(e) => setJobUrl(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="app-notes">
                Notes
              </label>
              <textarea
                id="app-notes"
                className="textarea"
                rows={3}
                placeholder="Recruiter details, referral, assessment links, key topics..."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setShowAddModal(false)}
              >
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? 'Saving...' : 'Save Application'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
