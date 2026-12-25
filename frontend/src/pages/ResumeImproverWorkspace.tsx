import React, { useEffect, useState } from 'react';
import { Check, Copy, Loader2, ShieldAlert, Sparkles } from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/ErrorBanner';
import type { ImprovementSectionType, ResumeImprovement } from '../types';

interface ResumeImproverWorkspaceProps {
  onOpenConfig: () => void;
}

const SECTION_LABELS: Record<ImprovementSectionType, { title: string; placeholder: string }> = {
  summary: {
    title: 'Professional Summary',
    placeholder:
      'Paste your current resume summary (e.g., "Software developer with 3 years experience working on Python backends and React apps looking for new roles...")',
  },
  experience: {
    title: 'Experience Bullet Points',
    placeholder:
      'Paste 1 to 6 work experience bullet points (e.g., "- Built REST APIs in FastAPI for customer orders\n- Helped reduce query latency on Postgres database")',
  },
  project: {
    title: 'Project Description',
    placeholder:
      'Paste your project overview and tech stack (e.g., "Built an e-commerce analytics dashboard using React, TypeScript, and SQLite to visualize daily sales...")',
  },
};

export const ResumeImproverWorkspace: React.FC<ResumeImproverWorkspaceProps> = ({
  onOpenConfig,
}) => {
  const [sectionType, setSectionType] = useState<ImprovementSectionType>('experience');
  const [targetRole, setTargetRole] = useState('');
  const [content, setContent] = useState('');
  const [jobContext, setJobContext] = useState('');

  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState<ResumeImprovement[]>([]);
  const [activeResult, setActiveResult] = useState<ResumeImprovement | null>(null);
  const [copiedKey, setCopiedKey] = useState<'primary' | 'alt' | null>(null);
  const [error, setError] = useState<Error | string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const items = await api.listImprovementHistory();
        setHistory(items);
        if (items.length > 0) setActiveResult(items[0]);
      } catch (err) {
        setError(err as Error);
      }
    })();
  }, []);

  const handleImprove = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (content.trim().length < 15) {
      setError('Please enter at least 15 characters of resume text to improve.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.improveResumeContent({
        section_type: sectionType,
        content: content.trim(),
        target_role: targetRole.trim() || undefined,
        job_context: jobContext.trim() || undefined,
      });
      const updated = await api.listImprovementHistory();
      setHistory(updated);
      setActiveResult(res);
    } catch (err) {
      setError(err as Error);
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = async (text: string, which: 'primary' | 'alt') => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(which);
      setTimeout(() => setCopiedKey(null), 2000);
    } catch {
      setError('Clipboard access was denied by the browser.');
    }
  };

  return (
    <div>
      <ErrorBanner error={error} onDismiss={() => setError(null)} onOpenConfig={onOpenConfig} />

      <div className="split-workspace">
        {/* Left Editor */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <form className="card" onSubmit={handleImprove}>
            <div className="card-header">
              <div>
                <h3 className="card-title">AI Resume Content Improver</h3>
                <p className="card-description">
                  Elevate clarity and impact while strictly preserving factual accuracy
                </p>
              </div>
            </div>

            <div className="form-group">
              <label className="form-label">Section Type</label>
              <div className="segmented-tabs" style={{ width: '100%', display: 'flex' }}>
                {(['summary', 'experience', 'project'] as const).map((type) => (
                  <button
                    key={type}
                    type="button"
                    style={{ flex: 1 }}
                    className={`seg-tab ${sectionType === type ? 'active' : ''}`}
                    onClick={() => setSectionType(type)}
                  >
                    {type === 'summary'
                      ? 'Summary'
                      : type === 'experience'
                      ? 'Experience'
                      : 'Projects'}
                  </button>
                ))}
              </div>
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="imp-target-role">
                Target Role (Optional)
              </label>
              <input
                id="imp-target-role"
                className="input"
                type="text"
                placeholder="e.g. Full-Stack Software Engineer"
                value={targetRole}
                onChange={(e) => setTargetRole(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="imp-original">
                Current {SECTION_LABELS[sectionType].title}
              </label>
              <textarea
                id="imp-original"
                className="textarea"
                rows={6}
                placeholder={SECTION_LABELS[sectionType].placeholder}
                value={content}
                onChange={(e) => setContent(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="imp-jd-context">
                Job Description Context (Optional)
              </label>
              <textarea
                id="imp-jd-context"
                className="textarea"
                rows={3}
                placeholder="Paste key requirements from a target job posting to align terminology..."
                value={jobContext}
                onChange={(e) => setJobContext(e.target.value)}
              />
            </div>

            <div
              className="alert alert-info"
              style={{ padding: '10px 12px', fontSize: '0.78rem', marginBottom: 14 }}
            >
              <ShieldAlert size={16} style={{ flexShrink: 0, marginTop: 2 }} />
              <span>
                <strong>Factual Guardrail:</strong> AI will never fabricate metrics or credentials.
                Bracketed placeholders like <code>[X%]</code> indicate where you can insert real
                numbers.
              </span>
            </div>

            <button type="submit" className="btn btn-primary btn-full" disabled={loading}>
              {loading ? (
                <>
                  <Loader2 size={16} className="spin" /> Rewriting with OpenRouter AI...
                </>
              ) : (
                <>
                  <Sparkles size={16} /> Improve {SECTION_LABELS[sectionType].title}
                </>
              )}
            </button>
          </form>

          {history.length > 0 && (
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Saved Rewrites ({history.length})</h3>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {history.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`history-item ${activeResult?.id === item.id ? 'selected' : ''}`}
                    onClick={() => setActiveResult(item)}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div
                        style={{
                          fontWeight: 600,
                          fontSize: '0.83rem',
                          textTransform: 'capitalize',
                        }}
                      >
                        {item.section_type} {item.target_role ? `• ${item.target_role}` : ''}
                      </div>
                      <div
                        style={{
                          fontSize: '0.74rem',
                          color: 'var(--text-muted)',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        {item.original_content}
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Output */}
        <div>
          {activeResult ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              <div className="card">
                <div className="card-header">
                  <div>
                    <div style={{ display: 'flex', gap: 8, marginBottom: 6 }}>
                      <span
                        className="badge badge-brand"
                        style={{ textTransform: 'capitalize' }}
                      >
                        {activeResult.section_type}
                      </span>
                      {activeResult.target_role && (
                        <span className="badge badge-neutral">{activeResult.target_role}</span>
                      )}
                      <span className="badge badge-neutral">Model: {activeResult.model_used}</span>
                    </div>
                    <h3 className="card-title">Recommended High-Impact Version</h3>
                  </div>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => handleCopy(activeResult.improved_content, 'primary')}
                  >
                    {copiedKey === 'primary' ? (
                      <>
                        <Check size={14} /> Copied!
                      </>
                    ) : (
                      <>
                        <Copy size={14} /> Copy Content
                      </>
                    )}
                  </button>
                </div>

                <div
                  style={{
                    padding: '16px',
                    background: 'var(--emerald-50)',
                    border: '1px solid var(--emerald-200)',
                    borderRadius: 'var(--radius-sm)',
                    whiteSpace: 'pre-wrap',
                    fontSize: '0.9rem',
                    lineHeight: 1.65,
                    color: 'var(--text-primary)',
                  }}
                >
                  {activeResult.improved_content}
                </div>
              </div>

              {activeResult.alternative_version && (
                <div className="card">
                  <div className="card-header">
                    <div>
                      <h3 className="card-title">Alternative Concise / ATS-Dense Version</h3>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() =>
                        handleCopy(activeResult.alternative_version || '', 'alt')
                      }
                    >
                      {copiedKey === 'alt' ? (
                        <>
                          <Check size={14} /> Copied!
                        </>
                      ) : (
                        <>
                          <Copy size={14} /> Copy Alternative
                        </>
                      )}
                    </button>
                  </div>

                  <div
                    style={{
                      padding: '15px',
                      background: 'var(--bg-subtle)',
                      borderRadius: 'var(--radius-sm)',
                      whiteSpace: 'pre-wrap',
                      fontSize: '0.88rem',
                      lineHeight: 1.6,
                    }}
                  >
                    {activeResult.alternative_version}
                  </div>
                </div>
              )}

              <div className="grid-2">
                <div className="card">
                  <h3 className="card-title" style={{ marginBottom: 10 }}>
                    Original Input
                  </h3>
                  <div
                    style={{
                      fontSize: '0.84rem',
                      color: 'var(--text-secondary)',
                      whiteSpace: 'pre-wrap',
                      lineHeight: 1.6,
                    }}
                  >
                    {activeResult.original_content}
                  </div>
                </div>

                <div className="card">
                  <h3 className="card-title" style={{ marginBottom: 10 }}>
                    What Changed &amp; Accuracy Notes
                  </h3>
                  <ul className="clean-list" style={{ marginBottom: 12 }}>
                    {activeResult.key_changes.map((c, idx) => (
                      <li key={idx}>
                        <span style={{ color: 'var(--brand-600)', fontWeight: 700 }}>•</span>
                        <span>{c}</span>
                      </li>
                    ))}
                  </ul>
                  {activeResult.impact_notes && (
                    <div
                      style={{
                        padding: 10,
                        borderRadius: 8,
                        background: 'var(--amber-50)',
                        border: '1px solid var(--amber-200)',
                        fontSize: '0.8rem',
                        color: 'var(--warn-text)',
                      }}
                    >
                      {activeResult.impact_notes}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ) : (
            <div className="empty-state">
              <div className="empty-icon">
                <Sparkles size={24} />
              </div>
              <h3 style={{ fontSize: '1.05rem', fontWeight: 700, marginBottom: 6 }}>
                Strengthen Summaries, Bullets &amp; Projects
              </h3>
              <p
                style={{
                  fontSize: '0.87rem',
                  color: 'var(--text-muted)',
                  maxWidth: 450,
                  margin: '0 auto',
                }}
              >
                Choose a resume section on the left, paste your current draft, and generate
                factually accurate, recruiter-ready phrasing you can copy in one click.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
