import React, { useEffect, useRef, useState } from 'react';
import {
  BookmarkPlus,
  Check,
  CheckCircle2,
  FileUp,
  Loader2,
  Target,
  XCircle,
} from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/ErrorBanner';
import { ResumePicker } from '../components/ResumePicker';
import { ScoreRing } from '../components/ScoreRing';
import type { JobMatch, ResumeSummary } from '../types';

interface JobMatchWorkspaceProps {
  resumes: ResumeSummary[];
  onResumesChanged: () => Promise<void>;
  onOpenConfig: () => void;
}

export const JobMatchWorkspace: React.FC<JobMatchWorkspaceProps> = ({
  resumes,
  onResumesChanged,
  onOpenConfig,
}) => {
  const [resumeMode, setResumeMode] = useState<'existing' | 'upload'>(
    resumes.length > 0 ? 'existing' : 'upload'
  );
  const [selectedResumeId, setSelectedResumeId] = useState<number | ''>(resumes[0]?.id ?? '');
  const [resumeFile, setResumeFile] = useState<File | null>(null);

  const [roleTitle, setRoleTitle] = useState('');
  const [companyName, setCompanyName] = useState('');
  const [jdMode, setJdMode] = useState<'paste' | 'upload'>('paste');
  const [jobDescription, setJobDescription] = useState('');
  const [jdFile, setJdFile] = useState<File | null>(null);
  const jdFileRef = useRef<HTMLInputElement | null>(null);

  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState<JobMatch[]>([]);
  const [activeMatch, setActiveMatch] = useState<JobMatch | null>(null);
  const [gapFilter, setGapFilter] = useState<'All' | 'Critical' | 'Important' | 'Nice-to-Have'>(
    'All'
  );
  const [savedToTrackerId, setSavedToTrackerId] = useState<number | null>(null);
  const [error, setError] = useState<Error | string | null>(null);

  useEffect(() => {
    if (resumes.length > 0 && selectedResumeId === '') {
      setSelectedResumeId(resumes[0].id);
      setResumeMode('existing');
    }
  }, [resumes, selectedResumeId]);

  useEffect(() => {
    void (async () => {
      try {
        const items = await api.listJobMatchHistory();
        setHistory(items);
        if (items.length > 0) setActiveMatch(items[0]);
      } catch (err) {
        setError(err as Error);
      }
    })();
  }, []);

  const handleRunMatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (resumeMode === 'existing' && !selectedResumeId) {
      setError('Please select an uploaded resume or upload a new file.');
      return;
    }
    if (resumeMode === 'upload' && !resumeFile) {
      setError('Please choose a PDF or DOCX resume file.');
      return;
    }
    if (jdMode === 'paste' && jobDescription.trim().length < 30) {
      setError('Please paste a job description with at least 30 characters.');
      return;
    }
    if (jdMode === 'upload' && !jdFile) {
      setError('Please select a job description file.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.runJobMatch({
        resumeId: resumeMode === 'existing' ? Number(selectedResumeId) : undefined,
        resumeFile: resumeMode === 'upload' && resumeFile ? resumeFile : undefined,
        roleTitle: roleTitle.trim() || undefined,
        companyName: companyName.trim() || undefined,
        jobDescription: jdMode === 'paste' ? jobDescription.trim() : undefined,
        jdFile: jdMode === 'upload' && jdFile ? jdFile : undefined,
      });
      if (resumeMode === 'upload') {
        await onResumesChanged();
        setResumeFile(null);
      }
      const updated = await api.listJobMatchHistory();
      setHistory(updated);
      setActiveMatch(res);
    } catch (err) {
      if (resumeMode === 'upload') await onResumesChanged();
      setError(err as Error);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveToTracker = async (match: JobMatch) => {
    setError(null);
    try {
      await api.createApplication({
        company_name: match.company_name || 'Target Company',
        role_title: match.role_title,
        status: 'Shortlisted',
        match_score: match.compatibility_score,
        resume_id: match.resume_id,
        resume_version_used: `Original: ${match.resume_filename}`,
        notes: `Verdict: ${match.verdict}. Missing skills: ${match.missing_skills.slice(0, 5).join(', ')}`,
      });
      setSavedToTrackerId(match.id);
    } catch (err) {
      setError(err as Error);
    }
  };

  const filteredGaps =
    activeMatch?.skill_gap_details.filter(
      (g) => gapFilter === 'All' || g.importance === gapFilter
    ) || [];

  return (
    <div>
      <ErrorBanner error={error} onDismiss={() => setError(null)} onOpenConfig={onOpenConfig} />

      <div className="split-workspace">
        {/* Left Form */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <form className="card" onSubmit={handleRunMatch}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Job Compatibility &amp; Skill Gaps</h3>
                <p className="card-description">
                  Measure technical, experience, and domain fit before applying
                </p>
              </div>
            </div>

            <ResumePicker
              resumes={resumes}
              mode={resumeMode}
              onModeChange={setResumeMode}
              selectedResumeId={selectedResumeId}
              onSelectResumeId={setSelectedResumeId}
              selectedFile={resumeFile}
              onSelectFile={setResumeFile}
            />

            <div className="grid-2" style={{ gap: 12 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="jm-role">
                  Role Title
                </label>
                <input
                  id="jm-role"
                  className="input"
                  type="text"
                  placeholder="e.g. AI Engineer"
                  value={roleTitle}
                  onChange={(e) => setRoleTitle(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="jm-company">
                  Company (Optional)
                </label>
                <input
                  id="jm-company"
                  className="input"
                  type="text"
                  placeholder="e.g. Stripe"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                />
              </div>
            </div>

            <div className="form-group">
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <label className="form-label">Job Description</label>
                <div className="segmented-tabs">
                  <button
                    type="button"
                    className={`seg-tab ${jdMode === 'paste' ? 'active' : ''}`}
                    onClick={() => setJdMode('paste')}
                  >
                    Paste
                  </button>
                  <button
                    type="button"
                    className={`seg-tab ${jdMode === 'upload' ? 'active' : ''}`}
                    onClick={() => setJdMode('upload')}
                  >
                    Upload File
                  </button>
                </div>
              </div>

              {jdMode === 'paste' ? (
                <textarea
                  className="textarea"
                  rows={7}
                  placeholder="Paste the complete job description..."
                  value={jobDescription}
                  onChange={(e) => setJobDescription(e.target.value)}
                />
              ) : (
                <>
                  <input
                    ref={jdFileRef}
                    type="file"
                    accept=".pdf,.docx,.txt"
                    style={{ display: 'none' }}
                    onChange={(e) => setJdFile(e.target.files?.[0] || null)}
                  />
                  <div
                    className={`dropzone ${jdFile ? 'active' : ''}`}
                    onClick={() => jdFileRef.current?.click()}
                  >
                    <FileUp size={24} color="var(--brand-600)" style={{ margin: '0 auto' }} />
                    <div className="dropzone-title">
                      {jdFile ? jdFile.name : 'Upload Job Description (.PDF, .DOCX, .TXT)'}
                    </div>
                  </div>
                </>
              )}
            </div>

            <button type="submit" className="btn btn-primary btn-full" disabled={loading}>
              {loading ? (
                <>
                  <Loader2 size={16} className="spin" /> Calculating Role Compatibility...
                </>
              ) : (
                <>
                  <Target size={16} /> Analyze Job Match
                </>
              )}
            </button>
          </form>

          {history.length > 0 && (
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Past Job Matches ({history.length})</h3>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {history.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`history-item ${activeMatch?.id === item.id ? 'selected' : ''}`}
                    onClick={() => setActiveMatch(item)}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: '0.84rem' }}>
                        {item.role_title}
                        {item.company_name ? ` @ ${item.company_name}` : ''}
                      </div>
                      <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                        {item.verdict} • {item.resume_filename}
                      </div>
                    </div>
                    <span className="badge badge-brand">{item.compatibility_score}%</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Report */}
        <div>
          {activeMatch ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              <div className="card">
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 20,
                    flexWrap: 'wrap',
                  }}
                >
                  <div style={{ flex: 1, minWidth: 250 }}>
                    <div style={{ display: 'flex', gap: 8, marginBottom: 8, flexWrap: 'wrap' }}>
                      <span className="badge badge-success">{activeMatch.verdict}</span>
                      <span className="badge badge-brand">{activeMatch.resume_filename}</span>
                      <span className="badge badge-neutral">Model: {activeMatch.model_used}</span>
                    </div>
                    <h2 style={{ fontSize: '1.35rem', fontWeight: 800 }}>
                      {activeMatch.role_title}
                      {activeMatch.company_name ? ` — ${activeMatch.company_name}` : ''}
                    </h2>
                    <p
                      style={{
                        fontSize: '0.87rem',
                        color: 'var(--text-secondary)',
                        marginTop: 8,
                        lineHeight: 1.6,
                      }}
                    >
                      {activeMatch.summary}
                    </p>

                    <div style={{ marginTop: 14 }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        disabled={savedToTrackerId === activeMatch.id}
                        onClick={() => handleSaveToTracker(activeMatch)}
                      >
                        {savedToTrackerId === activeMatch.id ? (
                          <>
                            <Check size={14} color="var(--emerald-600)" /> Saved to Application
                            Tracker
                          </>
                        ) : (
                          <>
                            <BookmarkPlus size={14} /> Save Role to Application Tracker
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                  <ScoreRing score={activeMatch.compatibility_score} label="Compatibility" />
                </div>

                {/* Sub-dimension fit bars */}
                <div
                  className="grid-3"
                  style={{
                    marginTop: 20,
                    paddingTop: 16,
                    borderTop: '1px solid var(--border-light)',
                  }}
                >
                  {[
                    { label: 'Technical Skills Fit', val: activeMatch.technical_fit_score },
                    { label: 'Experience Alignment', val: activeMatch.experience_fit_score },
                    { label: 'Education & Qualifications', val: activeMatch.education_fit_score },
                  ].map((dim) => (
                    <div key={dim.label}>
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          fontSize: '0.79rem',
                          fontWeight: 600,
                          marginBottom: 5,
                        }}
                      >
                        <span>{dim.label}</span>
                        <span>{dim.val}%</span>
                      </div>
                      <div className="progress-track" style={{ height: 7 }}>
                        <div
                          className="progress-fill"
                          style={{
                            width: `${dim.val}%`,
                            background:
                              dim.val >= 75 ? 'var(--emerald-600)' : 'var(--brand-600)',
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid-2">
                <div className="card">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                    <CheckCircle2 size={18} color="var(--emerald-600)" />
                    <h3 className="card-title">
                      Matching Skills ({activeMatch.matching_skills.length})
                    </h3>
                  </div>
                  <div className="chip-list">
                    {activeMatch.matching_skills.map((s, idx) => (
                      <span key={idx} className="badge badge-success">
                        {s}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="card">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                    <XCircle size={18} color="var(--rose-600)" />
                    <h3 className="card-title">
                      Missing Skills ({activeMatch.missing_skills.length})
                    </h3>
                  </div>
                  <div className="chip-list">
                    {activeMatch.missing_skills.length > 0 ? (
                      activeMatch.missing_skills.map((s, idx) => (
                        <span key={idx} className="badge badge-danger">
                          {s}
                        </span>
                      ))
                    ) : (
                      <span style={{ fontSize: '0.83rem', color: 'var(--text-muted)' }}>
                        No major skill gaps detected!
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {/* Granular Skill Gap Matrix */}
              {activeMatch.skill_gap_details.length > 0 && (
                <div className="card">
                  <div className="card-header" style={{ flexWrap: 'wrap' }}>
                    <div>
                      <h3 className="card-title">Detailed Skill Gap Matrix</h3>
                      <p className="card-description">
                        Evidence and concrete bridging guidance per skill
                      </p>
                    </div>
                    <div className="segmented-tabs">
                      {(['All', 'Critical', 'Important', 'Nice-to-Have'] as const).map((f) => (
                        <button
                          key={f}
                          type="button"
                          className={`seg-tab ${gapFilter === f ? 'active' : ''}`}
                          onClick={() => setGapFilter(f)}
                        >
                          {f}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div style={{ overflowX: 'auto' }}>
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Skill</th>
                          <th>Priority</th>
                          <th>Coverage</th>
                          <th>Evidence / Action Plan</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredGaps.map((row, idx) => (
                          <tr key={idx}>
                            <td style={{ fontWeight: 600 }}>{row.skill}</td>
                            <td>
                              <span
                                className={`badge ${
                                  row.importance === 'Critical'
                                    ? 'badge-danger'
                                    : row.importance === 'Important'
                                    ? 'badge-warning'
                                    : 'badge-neutral'
                                }`}
                              >
                                {row.importance}
                              </span>
                            </td>
                            <td>
                              <span
                                className={`badge ${
                                  row.status === 'Matched'
                                    ? 'badge-success'
                                    : row.status === 'Partial'
                                    ? 'badge-warning'
                                    : 'badge-danger'
                                }`}
                              >
                                {row.status}
                              </span>
                            </td>
                            <td style={{ color: 'var(--text-secondary)' }}>{row.guidance}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div className="card">
                <h3 className="card-title" style={{ marginBottom: 12 }}>
                  Positioning &amp; Improvement Strategy
                </h3>
                <ul className="clean-list">
                  {activeMatch.recommendations.map((rec, idx) => (
                    <li key={idx}>
                      <span style={{ color: 'var(--brand-600)', fontWeight: 700 }}>{idx + 1}.</span>
                      <span>{rec}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ) : (
            <div className="empty-state">
              <div className="empty-icon">
                <Target size={24} />
              </div>
              <h3 style={{ fontSize: '1.05rem', fontWeight: 700, marginBottom: 6 }}>
                Evaluate Role Compatibility &amp; Skill Gaps
              </h3>
              <p
                style={{
                  fontSize: '0.87rem',
                  color: 'var(--text-muted)',
                  maxWidth: 460,
                  margin: '0 auto',
                }}
              >
                Select your resume and paste a target job posting to generate multi-dimensional fit
                scores, skill gap breakdowns, and tailored application positioning advice.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
