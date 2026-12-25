import React, { useRef } from 'react';
import { FileText, UploadCloud } from 'lucide-react';
import type { ResumeSummary } from '../types';

interface ResumePickerProps {
  resumes: ResumeSummary[];
  mode: 'existing' | 'upload';
  onModeChange: (mode: 'existing' | 'upload') => void;
  selectedResumeId: number | '';
  onSelectResumeId: (id: number | '') => void;
  selectedFile: File | null;
  onSelectFile: (file: File | null) => void;
  maxUploadMb?: number;
}

export const ResumePicker: React.FC<ResumePickerProps> = ({
  resumes,
  mode,
  onModeChange,
  selectedResumeId,
  onSelectResumeId,
  selectedFile,
  onSelectFile,
  maxUploadMb = 10,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0] || null;
    onSelectFile(f);
  };

  return (
    <div className="form-group">
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <label className="form-label">Candidate Resume</label>
        <div className="segmented-tabs">
          <button
            type="button"
            className={`seg-tab ${mode === 'existing' ? 'active' : ''}`}
            onClick={() => onModeChange('existing')}
          >
            Saved ({resumes.length})
          </button>
          <button
            type="button"
            className={`seg-tab ${mode === 'upload' ? 'active' : ''}`}
            onClick={() => onModeChange('upload')}
          >
            Upload File
          </button>
        </div>
      </div>

      {mode === 'existing' ? (
        resumes.length > 0 ? (
          <select
            className="select"
            value={selectedResumeId}
            onChange={(e) => onSelectResumeId(e.target.value ? Number(e.target.value) : '')}
          >
            <option value="">Select an uploaded resume...</option>
            {resumes.map((r) => (
              <option key={r.id} value={r.id}>
                {r.filename} ({r.word_count} words
                {r.latest_score !== null ? ` • Score: ${r.latest_score}/100` : ''})
              </option>
            ))}
          </select>
        ) : (
          <div
            style={{
              padding: '14px',
              borderRadius: 'var(--radius-sm)',
              background: 'var(--bg-subtle)',
              fontSize: '0.82rem',
              color: 'var(--text-secondary)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
            }}
          >
            <span>No resumes saved yet. Upload a PDF or DOCX file first.</span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onModeChange('upload')}
            >
              Upload Now
            </button>
          </div>
        )
      ) : (
        <>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx"
            style={{ display: 'none' }}
            onChange={handleFileChange}
          />
          <div
            className={`dropzone ${selectedFile ? 'active' : ''}`}
            onClick={() => fileInputRef.current?.click()}
          >
            {selectedFile ? (
              <>
                <FileText size={26} color="var(--brand-600)" style={{ margin: '0 auto' }} />
                <div className="dropzone-title">{selectedFile.name}</div>
                <div className="dropzone-sub">
                  {(selectedFile.size / 1024).toFixed(1)} KB • Click to replace
                </div>
              </>
            ) : (
              <>
                <UploadCloud size={26} color="var(--text-muted)" style={{ margin: '0 auto' }} />
                <div className="dropzone-title">Click to select PDF or DOCX resume</div>
                <div className="dropzone-sub">Max file size {maxUploadMb} MB</div>
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
};
