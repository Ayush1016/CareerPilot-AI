import React, { useState } from 'react';
import { Loader2, MessageSquare, Send } from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/ErrorBanner';
import type { ResumeSummary } from '../types';

interface Props {
  resumes: ResumeSummary[];
  onOpenConfig: () => void;
}

interface ChatMessage {
  role: 'user' | 'assistant';
  text: string;
  sources?: Array<{ source_type: string; source_label: string }>;
  model?: string;
}

const SUGGESTIONS = [
  'Which technical skills am I missing most across my saved and discovered jobs?',
  'Which of my projects best demonstrates backend and GenAI capability?',
  'How should I prepare for my upcoming interviews based on my resume?',
  'What roles am I strongest for given my verified experience?',
];

export const AssistantWorkspace: React.FC<Props> = ({ resumes, onOpenConfig }) => {
  const [resumeId, setResumeId] = useState<number | ''>(
    (resumes.find((r) => r.is_active) || resumes[0])?.id ?? ''
  );
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [error, setError] = useState<Error | string | null>(null);

  const send = async (text: string) => {
    const q = text.trim();
    if (q.length < 3) return;
    setLoading(true);
    setError(null);
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    setQuestion('');
    try {
      const res = await fetch(
        `${(import.meta.env.VITE_API_BASE_URL || 'http://localhost:8765').replace(/\/$/, '')}/api/intelligence/chat`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question: q, resume_id: resumeId || undefined }),
        }
      );
      const data = await res.json();
      if (!res.ok) {
        const msg =
          typeof data?.detail === 'object'
            ? data.detail.message
            : data?.detail || 'Request failed.';
        throw new Error(msg);
      }
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: data.answer, sources: data.sources, model: data.model_used },
      ]);
    } catch (err) {
      setError(err as Error);
    } finally {
      setLoading(false);
    }
  };

  // Ensure api module stays imported cleanly
  void api;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <ErrorBanner error={error} onDismiss={() => setError(null)} onOpenConfig={onOpenConfig} />

      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <div>
            <h2 className="card-title">RAG-Grounded Career AI Assistant</h2>
            <p className="card-description">
              Retrieves relevant excerpts from your resume, saved jobs, and tracked applications
              before answering via OpenRouter.
            </p>
          </div>
          <select
            className="select"
            style={{ width: 240 }}
            value={resumeId}
            onChange={(e) => setResumeId(e.target.value ? Number(e.target.value) : '')}
          >
            <option value="">All resumes (prioritize active)</option>
            {resumes.map((r) => (
              <option key={r.id} value={r.id}>
                {r.display_name || r.filename}
              </option>
            ))}
          </select>
        </div>

        {messages.length === 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 18 }}>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', fontWeight: 600 }}>
              Suggested questions
            </div>
            <div className="chip-list">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => void send(s)}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginBottom: 16 }}>
          {messages.map((m, idx) => (
            <div
              key={idx}
              className="surface-well"
              style={{
                alignSelf: m.role === 'user' ? 'flex-end' : 'stretch',
                maxWidth: m.role === 'user' ? '78%' : '100%',
                background: m.role === 'user' ? 'var(--accent-soft)' : 'var(--bg-subtle)',
                borderColor: m.role === 'user' ? 'var(--accent-border)' : 'var(--border-light)',
              }}
            >
              <div style={{ fontSize: '0.73rem', fontWeight: 700, color: 'var(--text-muted)', marginBottom: 4 }}>
                {m.role === 'user' ? 'You' : `CareerPilot AI ${m.model ? `• ${m.model}` : ''}`}
              </div>
              <div style={{ fontSize: '0.88rem', whiteSpace: 'pre-wrap', lineHeight: 1.6 }}>
                {m.text}
              </div>
              {m.sources && m.sources.length > 0 && (
                <div style={{ marginTop: 10, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {m.sources.slice(0, 4).map((src, si) => (
                    <span key={si} className="badge badge-neutral">
                      {src.source_label}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void send(question);
          }}
          style={{ display: 'flex', gap: 10 }}
        >
          <input
            className="input"
            placeholder="Ask about your skill gaps, projects, matching roles, or interview prep..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={loading}
          />
          <button type="submit" className="btn btn-primary" disabled={loading || question.trim().length < 3}>
            {loading ? <Loader2 size={15} className="spin" /> : <Send size={15} />}
            Ask
          </button>
        </form>
      </div>

      <div className="surface-well" style={{ fontSize: '0.79rem', color: 'var(--text-secondary)', display: 'flex', gap: 8, alignItems: 'center' }}>
        <MessageSquare size={15} />
        <span>
          Grounded locally using TF-IDF retrieval over your stored SQLite records. No external
          vector database or fake answers are used.
        </span>
      </div>
    </div>
  );
};
