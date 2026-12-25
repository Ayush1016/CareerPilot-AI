import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  FileUp,
  Loader2,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/ErrorBanner';
import { ResumePicker } from '../components/ResumePicker';
import { ScoreRing } from '../components/ScoreRing';
import type { ATSAnalysis, ResumeSummary } from '../types';

interface AtsAnalyzerWorkspaceProps {
  resumes: ResumeSummary[];
  onResumesChanged: () => Promise<void>;
  onOpenConfig: () => void;
}

export const AtsAnalyzerWorkspace: React.FC<AtsAnalyzerWorkspaceProps> = ({
  resumes,
  onResumesChanged,
  onOpenConfig,
}) => {
  const [resumeMode, setResumeMode] = useState<'existing' | 'upload'>(
    resumes.length > 0 ? 'existing' : 'upload'
  );
  const [selectedResumeId, setSelectedResumeId] = useState<number | ''>(resumes[0]?.id ?? '');
  const [resumeFile, setResumeFile] = useState<File | null>(null);

  const [jdMode, setJdMode] = useState<'paste' | 'upload'>('paste');
  const [jobTitle, setJobTitle] = useState('');
  const [jobDescription, setJobDescription] = useState('');
  const [jdFile, setJdFile] = useState<File | null>(null);
  const jdFileRef = useRef<HTMLInputElement | null>(null);

  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState<ATSAnalysis[]>([]);
  const [activeResult, setActiveResult] = useState<ATSAnalysis | null>(null);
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
        const items = await api.listAtsHistory();
        setHistory(items);
        if (items.length > 0) setActiveResult(items[0]);
      } catch (err) {
        setError(err as Error);
      }
    })();
  }, []);

  const handleRunAts = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (resumeMode === 'existing' && !selectedResumeId) {
      setError('Please select a saved resume or switch to Upload File.');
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
      setError('Please select a job description file (.pdf, .docx, or .txt).');
      return;
    }

    setLoading(true);
    try {
      const result = await api.runAtsAnalysis({
        resumeId: resumeMode === 'existing' ? Number(selectedResumeId) : undefined,
        resumeFile: resumeMode === 'upload' && resumeFile ? resumeFile : undefined,
        jobTitle: jobTitle.trim() || undefined,
        jobDescription: jdMode === 'paste' ? jobDescription.trim() : undefined,
        jdFile: jdMode === 'upload' && jdFile ? jdFile : undefined,
      });
      if (resumeMode === 'upload') {
        await onResumesChanged();
        setResumeFile(null);
      }
      const updated = await api.listAtsHistory();
      setHistory(updated);
      setActiveResult(result);
    } catch (err) {
      if (resumeMode === 'upload') await onResumesChanged();
      setError(err as Error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <ErrorBanner error={error} onDismiss={() => setError(null)} onOpenConfig={onOpenConfig} />

      <div className="split-workspace">
        {/* Left Form */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <form className="card" onSubmit={handleRunAts}>
            <div className="card-header">
              <div>
                <h3 className="card-title">ATS Compatibility Check</h3>
                <p className="card-description">
                  Benchmark keyword coverage against a target job description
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

            <div className="form-group">
              <label className="form-label" htmlFor="ats-job-title">
                Target Role Title (Optional)
              </label>
              <input
                id="ats-job-title"
                className="input"
                type="text"
                placeholder="e.g. Senior Backend Engineer"
                value={jobTitle}
                onChange={(e) => setJobTitle(e.target.value)}
              />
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
                    Paste Text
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
                  placeholder="Paste the full job description including responsibilities, required skills, and qualifications..."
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
                    <div className="dropzone-sub">
                      {jdFile
                        ? `${(jdFile.size / 1024).toFixed(1)} KB • Click to replace`
                        : 'Click to browse document'}
                    </div>
                  </div>
                </>
              )}
            </div>

            <button type="submit" className="btn btn-primary btn-full" disabled={loading}>
              {loading ? (
                <>
                  <Loader2 size={16} className="spin" /> Scanning ATS Keywords...
                </>
              ) : (
                <>
                  <ShieldCheck size={16} /> Run ATS Analysis
                </>
              )}
            </button>
          </form>

          {history.length > 0 && (
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Recent ATS Scans ({history.length})</h3>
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
                          fontSize: '0.84rem',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        {item.job_title}
                      </div>
                      <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>
                        {item.resume_filename} • {item.keyword_coverage_pct}% keywords
                      </div>
                    </div>
                    <span className="badge badge-brand">{item.ats_score}/100</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Results */}
        <div>
          {activeResult ? (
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
                  <div style={{ flex: 1, minWidth: 240 }}>
                    <div style={{ display: 'flex', gap: 8, marginBottom: 6, flexWrap: 'wrap' }}>
                      <span className="badge badge-brand">{activeResult.resume_filename}</span>
                      <span className="badge badge-neutral">Model: {activeResult.model_used}</span>
                    </div>
                    <h2 style={{ fontSize: '1.3rem', fontWeight: 800 }}>
                      ATS Report: {activeResult.job_title}
                    </h2>
                    <p
                      style={{
                        fontSize: '0.87rem',
                        color: 'var(--text-secondary)',
                        marginTop: 8,
                        lineHeight: 1.6,
                      }}
                    >
                      {activeResult.summary}
                    </p>

                    <div style={{ marginTop: 16 }}>
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          fontSize: '0.82rem',
                          fontWeight: 600,
                          marginBottom: 6,
                        }}
                      >
                        <span>Keyword Coverage Rate</span>
                        <span>{activeResult.keyword_coverage_pct}%</span>
                      </div>
                      <div className="progress-track">
                        <div
                          className="progress-fill"
                          style={{
                            width: `${Math.min(100, activeResult.keyword_coverage_pct)}%`,
                            background:
                              activeResult.keyword_coverage_pct >= 70
                                ? 'var(--emerald-600)'
                                : 'var(--brand-600)',
                          }}
                        />
                      </div>
                    </div>
                  </div>
                  <ScoreRing score={activeResult.ats_score} label="ATS Score" />
                </div>
              </div>

              <div className="grid-2">
                <div className="card">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                    <CheckCircle2 size={18} color="var(--emerald-600)" />
                    <h3 className="card-title">
                      Matched Keywords ({activeResult.matched_keywords.length})
                    </h3>
                  </div>
                  <div className="chip-list">
                    {activeResult.matched_keywords.length > 0 ? (
                      activeResult.matched_keywords.map((kw, idx) => (
                        <span key={idx} className="badge badge-success">
                          {kw}
                        </span>
                      ))
                    ) : (
                      <span style={{ fontSize: '0.83rem', color: 'var(--text-muted)' }}>
                        No strong keyword matches detected.
                      </span>
                    )}
                  </div>
                </div>

                <div className="card">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                    <XCircle size={18} color="var(--rose-600)" />
                    <h3 className="card-title">
                      Missing Keywords ({activeResult.missing_keywords.length})
                    </h3>
                  </div>
                  <div className="chip-list">
                    {activeResult.missing_keywords.length > 0 ? (
                      activeResult.missing_keywords.map((kw, idx) => (
                        <span key={idx} className="badge badge-danger">
                          {kw}
                        </span>
                      ))
                    ) : (
                      <span style={{ fontSize: '0.83rem', color: 'var(--text-muted)' }}>
                        All primary JD keywords covered!
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <div className="grid-2">
                <div className="card">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                    <AlertTriangle size={18} color="var(--amber-600)" />
                    <h3 className="card-title">Missing Skills &amp; Parseability</h3>
                  </div>
                  {activeResult.missing_skills.length > 0 && (
                    <div className="chip-list" style={{ marginBottom: 14 }}>
                      {activeResult.missing_skills.map((sk, idx) => (
                        <span key={idx} className="badge badge-warning">
                          {sk}
                        </span>
                      ))}
                    </div>
                  )}
                  <ul className="clean-list">
                    {activeResult.formatting_findings.map((f, idx) => (
                      <li key={idx}>
                        <span>•</span>
                        <span>{f}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="card">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                    <ShieldCheck size={18} color="var(--brand-600)" />
                    <h3 className="card-title">ATS Optimization Actions</h3>
                  </div>
                  <ul className="clean-list">
                    {activeResult.recommendations.map((rec, idx) => (
                      <li key={idx}>
                        <span style={{ color: 'var(--brand-600)', fontWeight: 700 }}>
                          {idx + 1}.
                        </span>
                        <span>{rec}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          ) : (
            <div className="empty-state">
              <div className="empty-icon">
                <ShieldCheck size={24} />
              </div>
              <h3 style={{ fontSize: '1.05rem', fontWeight: 700, marginBottom: 6 }}>
                Compare Resume Against Any Job Description
              </h3>
              <p
                style={{
                  fontSize: '0.87rem',
                  color: 'var(--text-muted)',
                  maxWidth: 460,
                  margin: '0 auto',
                }}
              >
                Select or upload your resume, paste or upload a target job description, and run an
                ATS compatibility check to uncover missing keywords and actionable tailoring tips.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
