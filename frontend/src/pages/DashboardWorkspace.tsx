import React, { useEffect, useState } from 'react';
import {
  Activity,
  ArrowUpRight,
  Briefcase,
  FileSearch,
  Kanban,
  Loader2,
  MessageSquareCode,
  ShieldCheck,
  Sparkles,
  Target,
} from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/ErrorBanner';
import type { DashboardOverview, WorkspaceId } from '../types';

interface DashboardWorkspaceProps {
  onNavigate: (workspace: WorkspaceId) => void;
  onOpenConfig: () => void;
}

const STATUS_COLORS: Record<string, string> = {
  Discovered: '#6f8ba3',
  Shortlisted: '#4c94c4',
  'Ready to Apply': '#f59e0b',
  Applied: '#1677b8',
  Assessment: '#2998e8',
  Interview: '#28b8d5',
  'Offer Received': '#28d5b0',
  Rejected: '#e15b6d',
};

export const DashboardWorkspace: React.FC<DashboardWorkspaceProps> = ({
  onNavigate,
  onOpenConfig,
}) => {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const loadOverview = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getDashboardOverview();
      setData(res);
    } catch (err) {
      setError(err as Error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadOverview();
  }, []);

  if (loading) {
    return (
      <div className="card" style={{ textAlign: 'center', padding: 54 }}>
        <Loader2 size={28} className="spin" color="var(--brand-600)" />
        <p style={{ marginTop: 10, fontSize: '0.88rem', color: 'var(--text-muted)' }}>
          Loading workspace analytics...
        </p>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
      <ErrorBanner error={error} onDismiss={() => setError(null)} onOpenConfig={onOpenConfig} />

      {/* Top KPI Cards */}
      <div className="grid-4">
        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">Resumes Analyzed</span>
            <div
              className="stat-icon"
              style={{ background: 'var(--brand-50)', color: 'var(--brand-600)' }}
            >
              <FileSearch size={18} />
            </div>
          </div>
          <div className="stat-value">{data?.total_analyses ?? 0}</div>
          <div className="stat-meta">
            {data?.total_resumes ?? 0} uploaded • Avg score:{' '}
            <strong>{data?.avg_resume_score !== null && data?.avg_resume_score !== undefined ? `${data.avg_resume_score}/100` : '—'}</strong>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">ATS &amp; Job Matches</span>
            <div
              className="stat-icon"
              style={{ background: 'var(--emerald-50)', color: 'var(--emerald-600)' }}
            >
              <Target size={18} />
            </div>
          </div>
          <div className="stat-value">
            {(data?.total_ats_checks ?? 0) + (data?.total_job_matches ?? 0)}
          </div>
          <div className="stat-meta">
            Avg ATS:{' '}
            <strong>{data?.avg_ats_score !== null && data?.avg_ats_score !== undefined ? `${data.avg_ats_score}%` : '—'}</strong> •
            Avg Fit:{' '}
            <strong>{data?.avg_match_score !== null && data?.avg_match_score !== undefined ? `${data.avg_match_score}%` : '—'}</strong>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">Interview Readiness</span>
            <div
              className="stat-icon"
              style={{ background: 'var(--sky-50)', color: 'var(--sky-600)' }}
            >
              <MessageSquareCode size={18} />
            </div>
          </div>
          <div className="stat-value">
            {data?.interview_progress.answered_questions ?? 0}
            <span style={{ fontSize: '1rem', color: 'var(--text-muted)', fontWeight: 600 }}>
              /{data?.interview_progress.total_questions ?? 0}
            </span>
          </div>
          <div className="stat-meta">
            {data?.interview_progress.total_sessions ?? 0} sessions • Avg eval:{' '}
            <strong>
              {data?.interview_progress.avg_evaluation_score !== null &&
              data?.interview_progress.avg_evaluation_score !== undefined
                ? `${data.interview_progress.avg_evaluation_score}/100`
                : '—'}
            </strong>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-top">
            <span className="stat-label">Tracked Applications</span>
            <div
              className="stat-icon"
              style={{ background: 'var(--amber-50)', color: 'var(--amber-600)' }}
            >
              <Briefcase size={18} />
            </div>
          </div>
          <div className="stat-value">{data?.total_applications ?? 0}</div>
          <div className="stat-meta">
            {data?.total_improvements ?? 0} AI resume section rewrites saved
          </div>
        </div>
      </div>

      {/* Quick Launch Action Strip */}
      <div className="card" style={{ padding: '16px 20px' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 12,
          }}
        >
          <div>
            <div style={{ fontWeight: 700, fontSize: '0.92rem' }}>Quick Workspace Actions</div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
              Jump straight into any career workflow
            </div>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => onNavigate('job_hunter')}
            >
              <Target size={14} /> Open Job Hunter
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('assistant')}
            >
              <Sparkles size={14} /> AI Assistant
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('intelligence')}
            >
              <Activity size={14} /> Career Intel
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('resume')}
            >
              <FileSearch size={14} /> Upload &amp; Analyze Resume
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('ats')}
            >
              <ShieldCheck size={14} /> Run ATS Check
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('improver')}
            >
              <Sparkles size={14} /> Improve Bullet Points
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('job_match')}
            >
              <Target size={14} /> Match Job Description
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('interview')}
            >
              <MessageSquareCode size={14} /> Practice Interview
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('applications')}
            >
              <Kanban size={14} /> Track Application
            </button>
          </div>
        </div>
      </div>

      {/* Main Analytics Two-Column Grid */}
      <div className="grid-2">
        {/* Resume Analysis History */}
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Resume Analysis History</h3>
              <p className="card-description">Latest AI evaluations and extracted candidate scores</p>
            </div>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => onNavigate('resume')}
            >
              Open Analyzer <ArrowUpRight size={14} />
            </button>
          </div>

          {data && data.recent_analyses.length > 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {data.recent_analyses.map((analysis) => (
                <div
                  key={analysis.id}
                  className="history-item"
                  onClick={() => onNavigate('resume')}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') onNavigate('resume');
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div
                      style={{
                        fontWeight: 600,
                        fontSize: '0.87rem',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {analysis.candidate_name
                        ? `${analysis.candidate_name} — ${analysis.resume_filename}`
                        : analysis.resume_filename}
                    </div>
                    <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                      {analysis.headline || 'AI Resume Audit'} •{' '}
                      {new Date(analysis.created_at).toLocaleDateString()}
                    </div>
                  </div>
                  <span
                    className={`badge ${
                      analysis.overall_score >= 75
                        ? 'badge-success'
                        : analysis.overall_score >= 50
                        ? 'badge-brand'
                        : 'badge-warning'
                    }`}
                  >
                    {analysis.overall_score}/100
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-state" style={{ padding: '28px 18px' }}>
              <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: 12 }}>
                No resume analyses recorded yet. Upload a PDF or DOCX resume to generate your first
                audit.
              </p>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => onNavigate('resume')}
              >
                Analyze First Resume
              </button>
            </div>
          )}
        </div>

        {/* Interview Prep Progress & Application Pipeline */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Interview Preparation Progress</h3>
                <p className="card-description">
                  Completion rate and AI answer coaching performance
                </p>
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => onNavigate('interview')}
              >
                Practice <ArrowUpRight size={14} />
              </button>
            </div>

            {data && data.interview_progress.total_questions > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      fontSize: '0.82rem',
                      marginBottom: 6,
                    }}
                  >
                    <span style={{ fontWeight: 600 }}>Questions Practiced</span>
                    <span style={{ color: 'var(--text-muted)', fontWeight: 600 }}>
                      {data.interview_progress.answered_questions} /{' '}
                      {data.interview_progress.total_questions} (
                      {data.interview_progress.completion_rate_pct}%)
                    </span>
                  </div>
                  <div className="progress-track">
                    <div
                      className="progress-fill"
                      style={{
                        width: `${data.interview_progress.completion_rate_pct}%`,
                        background: 'var(--brand-600)',
                      }}
                    />
                  </div>
                </div>

                <div className="grid-2" style={{ gap: 12 }}>
                  <div style={{ padding: 12, background: 'var(--bg-subtle)', borderRadius: 8 }}>
                    <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>
                      Practice Sessions
                    </div>
                    <div style={{ fontSize: '1.15rem', fontWeight: 700 }}>
                      {data.interview_progress.total_sessions}
                    </div>
                  </div>
                  <div style={{ padding: 12, background: 'var(--bg-subtle)', borderRadius: 8 }}>
                    <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>
                      Avg Evaluation Score
                    </div>
                    <div style={{ fontSize: '1.15rem', fontWeight: 700 }}>
                      {data.interview_progress.avg_evaluation_score !== null
                        ? `${data.interview_progress.avg_evaluation_score}/100`
                        : 'Pending answers'}
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                No interview sessions created yet. Generate tailored technical &amp; HR questions
                from your resume and target job description.
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Job Application Pipeline</h3>
                <p className="card-description">Breakdown across application stages</p>
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => onNavigate('applications')}
              >
                Manage <ArrowUpRight size={14} />
              </button>
            </div>

            {data && data.total_applications > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {(
                  [
                    'Discovered',
                    'Shortlisted',
                    'Ready to Apply',
                    'Applied',
                    'Assessment',
                    'Interview',
                    'Offer Received',
                    'Rejected',
                  ] as const
                ).map((stage) => {
                  const count = data.applications_by_status[stage] || 0;
                  const pct = Math.round((count / data.total_applications) * 100);
                  return (
                    <div key={stage}>
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          fontSize: '0.79rem',
                          marginBottom: 4,
                        }}
                      >
                        <span style={{ fontWeight: 600 }}>{stage}</span>
                        <span style={{ color: 'var(--text-muted)' }}>
                          {count} ({pct}%)
                        </span>
                      </div>
                      <div className="progress-track" style={{ height: 6 }}>
                        <div
                          className="progress-fill"
                          style={{
                            width: `${pct}%`,
                            background: STATUS_COLORS[stage] || 'var(--brand-600)',
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                No job applications tracked yet. Add opportunities directly or save them from Job
                Matching.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Recent Activity Stream */}
      <div className="card">
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
            <Activity size={18} color="var(--brand-600)" />
            <div>
              <h3 className="card-title">Recent Workspace Activity</h3>
              <p className="card-description">Chronological audit trail across all modules</p>
            </div>
          </div>
        </div>

        {data && data.recent_activities.length > 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {data.recent_activities.map((item) => {
              const targetWorkspace: WorkspaceId =
                item.module === 'application' ? 'applications' : item.module;
              return (
                <div
                  key={item.id}
                  className="history-item"
                  onClick={() => onNavigate(targetWorkspace)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') onNavigate(targetWorkspace);
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 600, fontSize: '0.86rem' }}>{item.title}</div>
                    <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                      {item.subtitle} • {new Date(item.created_at).toLocaleString()}
                    </div>
                  </div>
                  {item.score !== null && (
                    <span className="badge badge-brand">Score: {item.score}</span>
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)', padding: '8px 0' }}>
            Your workspace activity feed will populate automatically as you upload resumes, run ATS
            checks, improve bullet points, practice interviews, and track applications.
          </div>
        )}
      </div>
    </div>
  );
};
