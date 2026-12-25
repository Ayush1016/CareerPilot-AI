import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Check,
  CheckCircle2,
  Edit3,
  Eye,
  FileCheck2,
  FileText,
  Loader2,
  Pencil,
  Plus,
  RotateCcw,
  Sparkles,
  Star,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/ErrorBanner';
import { ScoreRing } from '../components/ScoreRing';
import type {
  EmploymentRecord,
  ResumeAnalysis,
  ResumeDetail,
  ResumeProfile,
  ResumeSummary,
} from '../types';

interface ResumeAnalyzerWorkspaceProps {
  resumes: ResumeSummary[];
  onResumesChanged: () => Promise<void>;
  onOpenConfig: () => void;
}

const EMP_TYPES: EmploymentRecord['employment_type'][] = [
  'Full-time',
  'Internship',
  'Trainee / Apprenticeship',
  'Freelance',
  'Part-time',
  'Contract',
];

export const ResumeAnalyzerWorkspace: React.FC<ResumeAnalyzerWorkspaceProps> = ({
  resumes,
  onResumesChanged,
  onOpenConfig,
}) => {
  const [selectedResumeId, setSelectedResumeId] = useState<number | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadingOnly, setUploadingOnly] = useState(false);
  const [analyzingId, setAnalyzingId] = useState<number | 'new' | null>(null);

  // Strictly map analyses by resume_id so one resume's analysis is NEVER shown for another resume
  const [analysesByResumeId, setAnalysesByResumeId] = useState<Record<number, ResumeAnalysis>>({});
  const [profile, setProfile] = useState<ResumeProfile | null>(null);
  const [loadingProfile, setLoadingProfile] = useState(false);

  // Editable experience state
  const [editingExp, setEditingExp] = useState(false);
  const [draftRecords, setDraftRecords] = useState<EmploymentRecord[]>([]);
  const [savingExp, setSavingExp] = useState(false);

  // Rename, Preview, Text & Delete Confirmation modals
  const [renamingId, setRenamingId] = useState<number | null>(null);
  const [renameDraft, setRenameDraft] = useState('');
  const [textModalResume, setTextModalResume] = useState<ResumeDetail | null>(null);
  const [previewModalResume, setPreviewModalResume] = useState<ResumeDetail | null>(null);
  const [confirmDeleteResume, setConfirmDeleteResume] = useState<ResumeSummary | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [error, setError] = useState<Error | string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Default selectedResumeId to the active resume or first resume
  useEffect(() => {
    if (resumes.length === 0) {
      setSelectedResumeId(null);
      return;
    }
    if (selectedResumeId && resumes.some((r) => r.id === selectedResumeId)) {
      return;
    }
    const active = resumes.find((r) => r.is_active) || resumes[0];
    setSelectedResumeId(active.id);
  }, [resumes, selectedResumeId]);

  const loadAnalysesMap = useCallback(async () => {
    try {
      const list = await api.listResumeAnalyses();
      const map: Record<number, ResumeAnalysis> = {};
      // list is ordered newest-first; keep only the latest analysis per exact resume_id
      for (const item of list) {
        if (!map[item.resume_id]) {
          map[item.resume_id] = item;
        }
      }
      setAnalysesByResumeId(map);
    } catch (err) {
      setError(err as Error);
    }
  }, []);

  useEffect(() => {
    void loadAnalysesMap();
  }, [loadAnalysesMap]);

  const loadProfileForSelected = useCallback(async (resumeId: number) => {
    setLoadingProfile(true);
    try {
      const prof = await api.getResumeJobProfile(resumeId);
      setProfile(prof);
      setDraftRecords(prof.employment_records || []);
      setEditingExp(false);
    } catch (err) {
      setError(err as Error);
    } finally {
      setLoadingProfile(false);
    }
  }, []);

  useEffect(() => {
    if (selectedResumeId !== null) {
      void loadProfileForSelected(selectedResumeId);
    } else {
      setProfile(null);
    }
  }, [selectedResumeId, loadProfileForSelected]);

  const selectedResume = resumes.find((r) => r.id === selectedResumeId) || null;
  const activeAnalysis: ResumeAnalysis | null =
    selectedResumeId !== null ? analysesByResumeId[selectedResumeId] || null : null;

  const handleUploadOnly = async () => {
    if (!selectedFile) return;
    setUploadingOnly(true);
    setError(null);
    try {
      const created = await api.uploadResumeOnly(selectedFile);
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      await onResumesChanged();
      setSelectedResumeId(created.id);
    } catch (err) {
      setError(err as Error);
    } finally {
      setUploadingOnly(false);
    }
  };

  const handleUploadAndAnalyze = async () => {
    if (!selectedFile) return;
    setAnalyzingId('new');
    setError(null);
    try {
      const analysis = await api.uploadAndAnalyzeResume({ file: selectedFile });
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      await onResumesChanged();
      await loadAnalysesMap();
      setSelectedResumeId(analysis.resume_id);
    } catch (err) {
      await onResumesChanged();
      setError(err as Error);
    } finally {
      setAnalyzingId(null);
    }
  };

  const handleRunAnalysis = async (resumeId: number) => {
    setAnalyzingId(resumeId);
    setError(null);
    try {
      await api.uploadAndAnalyzeResume({ resumeId });
      await onResumesChanged();
      await loadAnalysesMap();
      setSelectedResumeId(resumeId);
      await loadProfileForSelected(resumeId);
    } catch (err) {
      setError(err as Error);
    } finally {
      setAnalyzingId(null);
    }
  };

  const handleSetActive = async (resumeId: number) => {
    setError(null);
    try {
      await api.activateResume(resumeId);
      await onResumesChanged();
      setSelectedResumeId(resumeId);
    } catch (err) {
      setError(err as Error);
    }
  };

  const handleSaveRename = async (resumeId: number) => {
    if (!renameDraft.trim()) return;
    setError(null);
    try {
      await api.renameResume(resumeId, renameDraft.trim());
      setRenamingId(null);
      await onResumesChanged();
      await loadAnalysesMap();
    } catch (err) {
      setError(err as Error);
    }
  };

  const handleOpenText = async (resumeId: number) => {
    setError(null);
    try {
      const detail = await api.getResume(resumeId);
      setTextModalResume(detail);
    } catch (err) {
      setError(err as Error);
    }
  };

  const handleOpenPreview = async (resumeId: number) => {
    setError(null);
    try {
      const detail = await api.getResume(resumeId);
      setPreviewModalResume(detail);
    } catch (err) {
      setError(err as Error);
    }
  };

  const handleConfirmDelete = async () => {
    if (!confirmDeleteResume) return;
    setDeleting(true);
    setError(null);
    try {
      const deletedId = confirmDeleteResume.id;
      await api.deleteResume(deletedId);
      setConfirmDeleteResume(null);
      await onResumesChanged();
      await loadAnalysesMap();
    } catch (err) {
      setError(err as Error);
    } finally {
      setDeleting(false);
    }
  };

  // Editable Experience Handlers
  const handleAddRecord = () => {
    setDraftRecords((prev) => [
      ...prev,
      {
        id: `emp-${Date.now()}`,
        company: '',
        designation: '',
        employment_type: 'Full-time',
        start_date: '2025-01',
        end_date: null,
        is_current: true,
      },
    ]);
  };

  const handleUpdateDraftRecord = (index: number, patch: Partial<EmploymentRecord>) => {
    setDraftRecords((prev) =>
      prev.map((rec, idx) => (idx === index ? { ...rec, ...patch } : rec))
    );
  };

  const handleRemoveDraftRecord = (index: number) => {
    setDraftRecords((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleSaveExperienceEdits = async () => {
    if (!selectedResumeId) return;
    for (const r of draftRecords) {
      if (!r.company.trim() || !r.designation.trim()) {
        setError('Each employment record must include both a Company Name and Designation.');
        return;
      }
    }
    setSavingExp(true);
    setError(null);
    try {
      const updated = await api.updateExperienceProfile(selectedResumeId, draftRecords);
      setProfile(updated);
      setDraftRecords(updated.employment_records);
      setEditingExp(false);
    } catch (err) {
      setError(err as Error);
    } finally {
      setSavingExp(false);
    }
  };

  const handleResetExperience = async () => {
    if (!selectedResumeId) return;
    setSavingExp(true);
    setError(null);
    try {
      const updated = await api.resetExperienceProfile(selectedResumeId);
      setProfile(updated);
      setDraftRecords(updated.employment_records);
      setEditingExp(false);
    } catch (err) {
      setError(err as Error);
    } finally {
      setSavingExp(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
      <ErrorBanner error={error} onDismiss={() => setError(null)} onOpenConfig={onOpenConfig} />

      {/* Section 1: Upload Bar & Resume Management Table */}
      <div className="card">
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 14,
            marginBottom: 18,
          }}
        >
          <div>
            <h2 className="card-title" style={{ fontSize: '1.08rem' }}>
              Resume Library &amp; Active Profile Selection
            </h2>
            <p className="card-description">
              Manage uploaded resumes, preview documents, set your active profile for job matching,
              and run transparent 8-category quality audits.
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.docx"
              style={{ display: 'none' }}
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
            />
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => fileInputRef.current?.click()}
            >
              <UploadCloud size={15} />
              {selectedFile ? selectedFile.name : 'Choose PDF / DOCX'}
            </button>

            {selectedFile && (
              <>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={uploadingOnly || analyzingId === 'new'}
                  onClick={handleUploadOnly}
                >
                  {uploadingOnly ? <Loader2 size={15} className="spin" /> : <Plus size={15} />}
                  Upload Only
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={uploadingOnly || analyzingId === 'new'}
                  onClick={handleUploadAndAnalyze}
                >
                  {analyzingId === 'new' ? (
                    <Loader2 size={15} className="spin" />
                  ) : (
                    <Sparkles size={15} />
                  )}
                  Upload &amp; Analyze
                </button>
              </>
            )}
          </div>
        </div>

        {resumes.length > 0 ? (
          <div style={{ overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Resume Name</th>
                  <th>Active Profile</th>
                  <th>Format &amp; Length</th>
                  <th>Uploaded</th>
                  <th>Analysis Status</th>
                  <th>Quality Score</th>
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {resumes.map((r) => {
                  const isSelected = r.id === selectedResumeId;
                  const ownAnalysis = analysesByResumeId[r.id] || null;
                  const isAnalyzed = r.analysis_status === 'analyzed' && r.latest_score !== null;

                  return (
                    <tr
                      key={r.id}
                      onClick={() => setSelectedResumeId(r.id)}
                      style={{
                        cursor: 'pointer',
                        background: isSelected ? 'var(--accent-soft)' : undefined,
                      }}
                    >
                      <td onClick={(e) => e.stopPropagation()}>
                        {renamingId === r.id ? (
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                            <input
                              className="input"
                              style={{ padding: '5px 8px', width: 210 }}
                              value={renameDraft}
                              onChange={(e) => setRenameDraft(e.target.value)}
                              autoFocus
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') void handleSaveRename(r.id);
                                if (e.key === 'Escape') setRenamingId(null);
                              }}
                            />
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => handleSaveRename(r.id)}
                            >
                              <Check size={13} />
                            </button>
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              onClick={() => setRenamingId(null)}
                            >
                              <X size={13} />
                            </button>
                          </div>
                        ) : (
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <button
                              type="button"
                              onClick={() => setSelectedResumeId(r.id)}
                              style={{
                                background: 'none',
                                border: 'none',
                                padding: 0,
                                fontWeight: 700,
                                color: 'var(--text-primary)',
                                cursor: 'pointer',
                                textAlign: 'left',
                              }}
                            >
                              {r.display_name || r.filename}
                            </button>
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              style={{ padding: 4 }}
                              title="Rename resume"
                              onClick={() => {
                                setRenamingId(r.id);
                                setRenameDraft(r.display_name || r.filename);
                              }}
                            >
                              <Pencil size={13} />
                            </button>
                          </div>
                        )}
                      </td>

                      <td onClick={(e) => e.stopPropagation()}>
                        {r.is_active ? (
                          <span className="badge badge-brand">
                            <Star size={12} /> Active Resume
                          </span>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={() => handleSetActive(r.id)}
                          >
                            Set Active
                          </button>
                        )}
                      </td>

                      <td className="mono" style={{ fontSize: '0.79rem', color: 'var(--text-secondary)' }}>
                        {r.file_type.toUpperCase()} • {r.word_count} words
                      </td>

                      <td style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                        {new Date(r.created_at).toLocaleDateString()}
                      </td>

                      <td>
                        {isAnalyzed ? (
                          <span className="badge badge-success">
                            <CheckCircle2 size={12} /> Analyzed
                          </span>
                        ) : (
                          <span className="badge badge-neutral">Not Analyzed</span>
                        )}
                      </td>

                      <td>
                        {isAnalyzed ? (
                          <span className="mono" style={{ fontWeight: 700, fontSize: '0.92rem' }}>
                            {ownAnalysis ? ownAnalysis.overall_score : r.latest_score}/100
                          </span>
                        ) : (
                          <span style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>—</span>
                        )}
                      </td>

                      <td style={{ textAlign: 'right' }} onClick={(e) => e.stopPropagation()}>
                        <div style={{ display: 'inline-flex', gap: 6, flexWrap: 'wrap' }}>
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            disabled={analyzingId === r.id}
                            onClick={() => handleRunAnalysis(r.id)}
                          >
                            {analyzingId === r.id ? (
                              <Loader2 size={13} className="spin" />
                            ) : (
                              <Sparkles size={13} />
                            )}
                            {isAnalyzed ? 'Re-Analyze' : 'Run Analysis'}
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleOpenPreview(r.id)}
                            title="Preview document"
                          >
                            <FileCheck2 size={13} /> Preview
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleOpenText(r.id)}
                            title="View extracted plain text"
                          >
                            <Eye size={13} /> Text
                          </button>
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => setConfirmDeleteResume(r)}
                            title="Delete resume"
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty-state">
            <div className="empty-icon">
              <FileText size={22} />
            </div>
            <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: 6 }}>
              No Resumes Uploaded Yet
            </h3>
            <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
              Choose a PDF or DOCX file above to extract your verified employment history and
              evaluate your resume quality.
            </p>
          </div>
        )}
      </div>

      {/* Section 2: Date-Verified & Editable Work Experience Profile */}
      {selectedResume && (
        <div className="card">
          <div className="card-header" style={{ flexWrap: 'wrap' }}>
            <div>
              <div className="page-eyebrow">Date-Verified Employment Engine</div>
              <h3 className="card-title" style={{ fontSize: '1.06rem' }}>
                Verified Work Experience — {selectedResume.display_name || selectedResume.filename}
              </h3>
              <p className="card-description">
                Calculated strictly from non-overlapping employment dates (graduation years and
                academic/personal projects are never counted as work experience).
              </p>
            </div>

            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              {profile?.user_edited_experience && !editingExp && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={savingExp}
                  onClick={handleResetExperience}
                >
                  <RotateCcw size={13} /> Reset to Auto-Extracted
                </button>
              )}
              {!editingExp ? (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setEditingExp(true)}
                >
                  <Edit3 size={13} /> Edit Experience Profile
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => {
                      setDraftRecords(profile?.employment_records || []);
                      setEditingExp(false);
                    }}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={savingExp}
                    onClick={handleSaveExperienceEdits}
                  >
                    {savingExp ? <Loader2 size={13} className="spin" /> : <Check size={13} />}
                    Save Verified Experience
                  </button>
                </>
              )}
            </div>
          </div>

          {loadingProfile ? (
            <div style={{ padding: 20, textAlign: 'center' }}>
              <Loader2 size={22} className="spin" />
            </div>
          ) : profile ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div className="grid-3">
                <div className="surface-well">
                  <div className="stat-label">Total Verified Experience</div>
                  <div style={{ fontSize: '1.02rem', fontWeight: 700, marginTop: 4 }}>
                    {profile.experience_display}
                  </div>
                </div>
                <div className="surface-well">
                  <div className="stat-label">Verification &amp; Confidence</div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 4 }}>
                    <span
                      className={`badge ${
                        profile.verification_status === 'Verified' ||
                        profile.verification_status === 'User Verified'
                          ? 'badge-success'
                          : profile.verification_status === 'Experience Not Verified'
                          ? 'badge-warning'
                          : 'badge-neutral'
                      }`}
                    >
                      {profile.verification_status}
                    </span>
                    <span style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                      {profile.confidence_label}
                    </span>
                  </div>
                </div>
                <div className="surface-well">
                  <div className="stat-label">Verified Experience Band</div>
                  <div style={{ fontSize: '0.96rem', fontWeight: 700, marginTop: 4 }}>
                    {profile.seniority_level}
                  </div>
                </div>
              </div>

              {!editingExp ? (
                <>
                  {profile.employment_records.length > 0 ? (
                    <div style={{ overflowX: 'auto' }}>
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Designation</th>
                            <th>Company</th>
                            <th>Employment Type</th>
                            <th>Joining – Leaving</th>
                            <th>Verified Duration</th>
                          </tr>
                        </thead>
                        <tbody>
                          {profile.employment_records.map((rec, i) => (
                            <tr key={rec.id || i}>
                              <td style={{ fontWeight: 600 }}>{rec.designation}</td>
                              <td>{rec.company}</td>
                              <td>
                                <span className="badge badge-neutral">{rec.employment_type}</span>
                              </td>
                              <td className="mono" style={{ fontSize: '0.8rem' }}>
                                {rec.start_label || rec.start_date || 'Missing'} –{' '}
                                {rec.is_current
                                  ? 'Present'
                                  : rec.end_label || rec.end_date || 'Missing'}
                              </td>
                              <td className="mono" style={{ fontWeight: 600 }}>
                                {rec.duration_label}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="surface-well" style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>
                      No professional employment entries listed on this resume. Click{' '}
                      <strong>Edit Experience Profile</strong> if you want to add dated employment
                      or internship records manually.
                    </div>
                  )}

                  {profile.calculation_details.length > 0 && (
                    <div style={{ fontSize: '0.79rem', color: 'var(--text-muted)' }}>
                      <strong>Calculation Methodology:</strong>{' '}
                      {profile.calculation_details.join(' ')}
                    </div>
                  )}
                </>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  {draftRecords.map((rec, idx) => (
                    <div
                      key={rec.id || idx}
                      className="surface-well"
                      style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(155px, 1fr))', gap: 10, alignItems: 'end' }}
                    >
                      <div>
                        <label className="form-label">Designation *</label>
                        <input
                          className="input"
                          value={rec.designation}
                          placeholder="e.g. Software Engineer"
                          onChange={(e) =>
                            handleUpdateDraftRecord(idx, { designation: e.target.value })
                          }
                        />
                      </div>
                      <div>
                        <label className="form-label">Company *</label>
                        <input
                          className="input"
                          value={rec.company}
                          placeholder="e.g. TCS"
                          onChange={(e) =>
                            handleUpdateDraftRecord(idx, { company: e.target.value })
                          }
                        />
                      </div>
                      <div>
                        <label className="form-label">Type</label>
                        <select
                          className="select"
                          value={rec.employment_type}
                          onChange={(e) =>
                            handleUpdateDraftRecord(idx, {
                              employment_type: e.target.value as EmploymentRecord['employment_type'],
                            })
                          }
                        >
                          {EMP_TYPES.map((t) => (
                            <option key={t} value={t}>
                              {t}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="form-label">Start (YYYY-MM)</label>
                        <input
                          type="month"
                          className="input"
                          value={rec.start_date || ''}
                          onChange={(e) =>
                            handleUpdateDraftRecord(idx, { start_date: e.target.value || null })
                          }
                        />
                      </div>
                      <div>
                        <label className="form-label">End (YYYY-MM)</label>
                        <input
                          type="month"
                          className="input"
                          disabled={rec.is_current}
                          value={rec.is_current ? '' : rec.end_date || ''}
                          onChange={(e) =>
                            handleUpdateDraftRecord(idx, { end_date: e.target.value || null })
                          }
                        />
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                        <label style={{ fontSize: '0.8rem', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                          <input
                            type="checkbox"
                            checked={rec.is_current}
                            onChange={(e) =>
                              handleUpdateDraftRecord(idx, {
                                is_current: e.target.checked,
                                end_date: e.target.checked ? null : rec.end_date,
                              })
                            }
                          />
                          Current
                        </label>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => handleRemoveDraftRecord(idx)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                  ))}

                  <div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={handleAddRecord}
                    >
                      <Plus size={14} /> Add Employment / Internship Row
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : null}
        </div>
      )}

      {/* Section 3: Selected Resume's Own 8-Category Quality Analysis */}
      {selectedResume && (
        <>
          {activeAnalysis ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
              <div className="card">
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 24,
                    flexWrap: 'wrap',
                  }}
                >
                  <div style={{ flex: 1, minWidth: 260 }}>
                    <div className="page-eyebrow">
                      Standalone Resume Quality Audit • Resume #{selectedResume.id}
                    </div>
                    <h3 style={{ fontSize: '1.35rem', fontWeight: 800 }}>
                      {activeAnalysis.candidate_name || selectedResume.display_name}
                    </h3>
                    {activeAnalysis.headline && (
                      <div
                        style={{
                          fontSize: '0.9rem',
                          fontWeight: 600,
                          color: 'var(--accent-text)',
                          marginTop: 2,
                        }}
                      >
                        {activeAnalysis.headline}
                      </div>
                    )}
                    <p
                      style={{
                        fontSize: '0.88rem',
                        color: 'var(--text-secondary)',
                        marginTop: 10,
                        lineHeight: 1.65,
                      }}
                    >
                      {activeAnalysis.summary}
                    </p>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: 10 }}>
                      Note: Resume Quality Score measures intrinsic document strength across 8
                      weighted pillars—distinct from job-specific compatibility scores in Job
                      Discovery.
                    </div>
                  </div>
                  <ScoreRing score={activeAnalysis.overall_score} label="Resume Quality" />
                </div>

                {/* 8-Category Transparent Score Breakdown */}
                {activeAnalysis.category_scores && activeAnalysis.category_scores.length > 0 && (
                  <div
                    style={{
                      marginTop: 22,
                      paddingTop: 18,
                      borderTop: '1px solid var(--border-light)',
                    }}
                  >
                    <div
                      style={{
                        fontSize: '0.82rem',
                        fontWeight: 700,
                        marginBottom: 12,
                        color: 'var(--text-primary)',
                      }}
                    >
                      Category-Wise Scoring Methodology
                    </div>
                    <div className="grid-4" style={{ gap: 14 }}>
                      {activeAnalysis.category_scores.map((cat) => (
                        <div key={cat.key} className="surface-well" style={{ padding: '12px 14px' }}>
                          <div
                            style={{
                              display: 'flex',
                              justifyContent: 'space-between',
                              fontSize: '0.8rem',
                              fontWeight: 700,
                              marginBottom: 6,
                            }}
                          >
                            <span>{cat.label}</span>
                            <span className="mono">{cat.score}/100</span>
                          </div>
                          <div className="progress-track" style={{ marginBottom: 6 }}>
                            <div
                              className="progress-fill"
                              style={{
                                width: `${cat.score}%`,
                                background:
                                  cat.score >= 76
                                    ? 'var(--ok-text)'
                                    : cat.score >= 50
                                    ? 'var(--accent)'
                                    : 'var(--warn-text)',
                              }}
                            />
                          </div>
                          <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)' }}>
                            Weight {cat.weight_pct}% • {cat.rationale}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <div className="grid-3">
                <div className="card">
                  <h4 className="card-title" style={{ marginBottom: 12 }}>
                    Key Strengths
                  </h4>
                  <ul className="clean-list">
                    {activeAnalysis.strengths.map((s, i) => (
                      <li key={i}>
                        <span style={{ color: 'var(--ok-text)', fontWeight: 700 }}>+</span>
                        <span>{s}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="card">
                  <h4 className="card-title" style={{ marginBottom: 12 }}>
                    Weaknesses &amp; Gaps
                  </h4>
                  <ul className="clean-list">
                    {activeAnalysis.weaknesses.map((w, i) => (
                      <li key={i}>
                        <span style={{ color: 'var(--err-text)', fontWeight: 700 }}>–</span>
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="card">
                  <h4 className="card-title" style={{ marginBottom: 12 }}>
                    Actionable Recommendations
                  </h4>
                  <ul className="clean-list">
                    {activeAnalysis.recommendations.map((rec, i) => (
                      <li key={i}>
                        <span className="mono" style={{ color: 'var(--accent-text)', fontWeight: 700 }}>
                          {i + 1}.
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
                <Sparkles size={22} />
              </div>
              <h3 style={{ fontSize: '1.04rem', fontWeight: 700, marginBottom: 6 }}>
                "{selectedResume.display_name || selectedResume.filename}" Has Not Been Analyzed Yet
              </h3>
              <p
                style={{
                  fontSize: '0.86rem',
                  color: 'var(--text-secondary)',
                  maxWidth: 480,
                  margin: '0 auto 16px',
                }}
              >
                CareerPilot never displays placeholder scores or reuses another resume's audit. Run
                analysis below to compute this document's 8-category quality breakdown and AI
                recommendations.
              </p>
              <button
                type="button"
                className="btn btn-primary"
                disabled={analyzingId === selectedResume.id}
                onClick={() => handleRunAnalysis(selectedResume.id)}
              >
                {analyzingId === selectedResume.id ? (
                  <>
                    <Loader2 size={15} className="spin" /> Analyzing Document...
                  </>
                ) : (
                  <>
                    <Sparkles size={15} /> Run Resume Quality Analysis
                  </>
                )}
              </button>
            </div>
          )}
        </>
      )}

      {/* Preview Modal (PDF iframe when binary stored, clean formatted document preview otherwise) */}
      {previewModalResume && (
        <div className="modal-backdrop" onClick={() => setPreviewModalResume(null)}>
          <div
            className="modal-panel"
            style={{ maxWidth: 880 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <div>
                <h3 className="card-title">
                  Resume Preview — {previewModalResume.display_name || previewModalResume.filename}
                </h3>
                <p className="card-description">
                  {previewModalResume.file_type.toUpperCase()} • {previewModalResume.word_count}{' '}
                  words
                </p>
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setPreviewModalResume(null)}
              >
                <X size={18} />
              </button>
            </div>

            {previewModalResume.has_raw_file && previewModalResume.file_type === 'pdf' ? (
              <iframe
                title="PDF Resume Preview"
                src={api.getResumeFileUrl(previewModalResume.id)}
                style={{
                  width: '100%',
                  height: '68vh',
                  border: '1px solid var(--border-light)',
                  borderRadius: 8,
                }}
              />
            ) : (
              <div
                className="surface-well"
                style={{
                  maxHeight: '65vh',
                  overflowY: 'auto',
                  whiteSpace: 'pre-wrap',
                  fontSize: '0.85rem',
                  lineHeight: 1.65,
                }}
              >
                {previewModalResume.extracted_text}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Extracted Raw Text Modal */}
      {textModalResume && (
        <div className="modal-backdrop" onClick={() => setTextModalResume(null)}>
          <div
            className="modal-panel"
            style={{ maxWidth: 760 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <div>
                <h3 className="card-title">
                  Extracted Plain Text — {textModalResume.display_name || textModalResume.filename}
                </h3>
                <p className="card-description">
                  Exact parsed text sent to experience verification and matching engines
                </p>
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setTextModalResume(null)}
              >
                <X size={18} />
              </button>
            </div>
            <pre
              className="code-box"
              style={{ whiteSpace: 'pre-wrap', maxHeight: '60vh', overflowY: 'auto' }}
            >
              {textModalResume.extracted_text}
            </pre>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {confirmDeleteResume && (
        <div className="modal-backdrop" onClick={() => setConfirmDeleteResume(null)}>
          <div
            className="modal-panel"
            style={{ maxWidth: 460 }}
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="card-title" style={{ marginBottom: 8 }}>
              Delete Resume Permanently?
            </h3>
            <p style={{ fontSize: '0.86rem', color: 'var(--text-secondary)', marginBottom: 18 }}>
              Are you sure you want to delete{' '}
              <strong>
                {confirmDeleteResume.display_name || confirmDeleteResume.filename}
              </strong>{' '}
              and its associated analyses? This action cannot be undone.
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setConfirmDeleteResume(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                disabled={deleting}
                onClick={handleConfirmDelete}
              >
                {deleting ? 'Deleting...' : 'Confirm Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
