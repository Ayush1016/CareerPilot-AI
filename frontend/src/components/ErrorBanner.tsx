import React from 'react';
import { AlertTriangle, KeyRound, X } from 'lucide-react';
import { ApiError } from '../services/api';

interface ErrorBannerProps {
  error: Error | ApiError | string | null;
  onDismiss?: () => void;
  onOpenConfig?: () => void;
}

export const ErrorBanner: React.FC<ErrorBannerProps> = ({ error, onDismiss, onOpenConfig }) => {
  if (!error) return null;

  const isApiErr = error instanceof ApiError;
  const isMissingKey = isApiErr && error.isMissingApiKey;
  const message = typeof error === 'string' ? error : error.message;

  if (isMissingKey) {
    return (
      <div className="alert alert-warning" role="alert">
        <KeyRound size={20} style={{ flexShrink: 0, marginTop: 2 }} />
        <div style={{ flex: 1 }}>
          <div style={{ fontWeight: 700, marginBottom: 3 }}>
            OpenRouter API Key Required for Live AI Analysis
          </div>
          <div style={{ lineHeight: 1.5 }}>{message}</div>
          {onOpenConfig && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              style={{ marginTop: 10 }}
              onClick={onOpenConfig}
            >
              View Setup Instructions
            </button>
          )}
        </div>
        {onDismiss && (
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={onDismiss}
            aria-label="Dismiss message"
          >
            <X size={16} />
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="alert alert-error" role="alert">
      <AlertTriangle size={20} style={{ flexShrink: 0, marginTop: 2 }} />
      <div style={{ flex: 1 }}>
        <div style={{ fontWeight: 700, marginBottom: 2 }}>Action could not be completed</div>
        <div>{message}</div>
      </div>
      {onDismiss && (
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={onDismiss}
          aria-label="Dismiss error"
        >
          <X size={16} />
        </button>
      )}
    </div>
  );
};
