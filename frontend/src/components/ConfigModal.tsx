import React, { useState } from 'react';
import { CheckCircle2, KeyRound, RefreshCw, Server, X } from 'lucide-react';
import type { ConfigStatus } from '../types';

interface ConfigModalProps {
  isOpen: boolean;
  onClose: () => void;
  config: ConfigStatus | null;
  onRefresh: () => Promise<void>;
}

export const ConfigModal: React.FC<ConfigModalProps> = ({
  isOpen,
  onClose,
  config,
  onRefresh,
}) => {
  const [checking, setChecking] = useState(false);

  if (!isOpen) return null;

  const handleRecheck = async () => {
    setChecking(true);
    try {
      await onRefresh();
    } finally {
      setChecking(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="card-header" style={{ marginBottom: 14 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div
              className="stat-icon"
              style={{ background: 'var(--brand-50)', color: 'var(--brand-600)' }}
            >
              <Server size={18} />
            </div>
            <div>
              <h3 className="card-title">System &amp; OpenRouter AI Configuration</h3>
              <p className="card-description">Backend environment and LLM provider diagnostics</p>
            </div>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        <div
          style={{
            padding: '14px 16px',
            borderRadius: 'var(--radius-md)',
            background: config?.ai_configured ? 'var(--emerald-50)' : 'var(--amber-50)',
            border: `1px solid ${
              config?.ai_configured ? 'var(--emerald-200)' : 'var(--amber-200)'
            }`,
            marginBottom: 18,
            display: 'flex',
            gap: 12,
            alignItems: 'flex-start',
          }}
        >
          {config?.ai_configured ? (
            <CheckCircle2 size={20} color="var(--emerald-600)" style={{ flexShrink: 0 }} />
          ) : (
            <KeyRound size={20} color="var(--amber-600)" style={{ flexShrink: 0 }} />
          )}
          <div style={{ fontSize: '0.85rem' }}>
            <div style={{ fontWeight: 700, marginBottom: 3 }}>
              {config?.ai_configured
                ? 'OpenRouter API Key Configured'
                : 'OpenRouter API Key Not Set'}
            </div>
            <div>
              {config?.message ||
                'Unable to reach backend configuration endpoint. Make sure the FastAPI server is running.'}
            </div>
          </div>
        </div>

        {config && (
          <div className="grid-2" style={{ gap: 12, marginBottom: 18 }}>
            <div style={{ padding: 12, background: 'var(--bg-subtle)', borderRadius: 8 }}>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 600 }}>
                ACTIVE MODEL
              </div>
              <div style={{ fontSize: '0.86rem', fontWeight: 600, marginTop: 2 }}>
                {config.model}
              </div>
            </div>
            <div style={{ padding: 12, background: 'var(--bg-subtle)', borderRadius: 8 }}>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 600 }}>
                DATABASE ENGINE
              </div>
              <div style={{ fontSize: '0.86rem', fontWeight: 600, marginTop: 2 }}>
                {config.database_type} (Max Upload: {config.max_upload_size_mb} MB)
              </div>
            </div>
          </div>
        )}

        <div style={{ marginBottom: 18 }}>
          <div className="form-label" style={{ marginBottom: 6 }}>
            How to Configure Your OpenRouter Key
          </div>
          <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginBottom: 10 }}>
            Open <code>backend/.env</code> in your workspace and set your OpenRouter API key. No
            restart is required—click <strong>Re-check Status</strong> below once saved:
          </p>
          <pre className="code-box">
            {`OPENROUTER_API_KEY=sk-or-v1-your-actual-key
OPENROUTER_MODEL=openai/gpt-4o-mini`}
          </pre>
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleRecheck}
            disabled={checking}
          >
            <RefreshCw size={15} className={checking ? 'spin' : ''} />
            {checking ? 'Checking...' : 'Re-check Status'}
          </button>
          <button type="button" className="btn btn-primary" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
