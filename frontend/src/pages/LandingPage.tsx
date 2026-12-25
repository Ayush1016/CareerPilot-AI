import React from 'react';
import {
  ArrowRight,
  Bell,
  Compass,
  FileSearch,
  Kanban,
  LineChart,
  MessageSquare,
  Mic,
  Radar,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { ThemeSwitcher } from '../components/ThemeSwitcher';
import type { ConfigStatus, WorkspaceId } from '../types';

interface LandingPageProps {
  onNavigate: (workspace: WorkspaceId) => void;
  config: ConfigStatus | null;
  onOpenConfig: () => void;
}

const MODULES: Array<{ id: WorkspaceId; title: string; text: string; icon: React.ReactNode }> = [
  { id: 'job_hunter', title: 'Job Discovery', text: 'Roles ranked by real fit with your verified skills and experience. India and global modes with INR LPA conversion.', icon: <Radar size={18} /> },
  { id: 'resume', title: 'Resumes', text: 'Experience calculated strictly from actual employment dates, plus an 8-category auditable quality score.', icon: <FileSearch size={18} /> },
  { id: 'applications', title: 'Tracker', text: 'Track every stage from discovered to offer, linked to the exact resume version used.', icon: <Kanban size={18} /> },
  { id: 'ats', title: 'ATS Analyzer', text: 'Measure real keyword coverage and missing skills against any target job description.', icon: <ShieldCheck size={18} /> },
  { id: 'improver', title: 'Improver', text: 'Rewrite summaries, bullets, and projects truthfully without inventing fake metrics.', icon: <Sparkles size={18} /> },
  { id: 'interview', title: 'Interview Prep', text: 'Practice tailored technical and HR questions drawn from your resume and JD.', icon: <Mic size={18} /> },
  { id: 'assistant', title: 'AI Assistant', text: 'RAG-grounded answers citing your actual resume, discovered jobs, and applications.', icon: <MessageSquare size={18} /> },
  { id: 'intelligence', title: 'Intelligence', text: 'Skill gaps, phased learning roadmap, company hiring signals, salaries, and trends.', icon: <LineChart size={18} /> },
  { id: 'notifications', title: 'Alerts', text: 'Deduplicated job alerts, expiry checks, follow-up reminders, and daily digest preview.', icon: <Bell size={18} /> },
];

export const LandingPage: React.FC<LandingPageProps> = ({ onNavigate, config, onOpenConfig }) => (
  <div className="landing-wrapper">
    <header className="landing-nav">
      <div className="brand-mark" style={{ cursor: 'default' }}>
        <span className="brand-glyph">
          <Compass size={18} />
        </span>
        <div>
          <div className="brand-wordmark">CareerPilot AI</div>
          <div className="brand-sub">Career Intelligence</div>
        </div>
      </div>
      <div className="header-controls">
        <button type="button" className="btn btn-secondary btn-sm" onClick={onOpenConfig}>
          <span className={`status-dot ${config?.ai_configured ? 'online' : 'warning'}`} />
          {config?.ai_configured ? 'AI Ready' : 'Set API key'}
        </button>
        <ThemeSwitcher />
      </div>
    </header>

    <section className="landing-hero">
      <div className="landing-kicker">
        <Sparkles size={13} />
        AI Career Intelligence Platform
      </div>
      <h1 className="landing-headline">
        Navigate your next role with <em>precision &amp; clarity.</em>
      </h1>
      <p className="landing-lead">
        CareerPilot verifies your experience from real dates, scores each resume on its own
        content, discovers India &amp; Global engineering roles, and powers RAG-grounded career
        coaching — all inside one coastal-blue workspace.
      </p>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        <button type="button" className="btn btn-primary btn-lg" onClick={() => onNavigate('dashboard')}>
          Open Dashboard <ArrowRight size={17} />
        </button>
        <button type="button" className="btn btn-secondary btn-lg" onClick={() => onNavigate('job_hunter')}>
          Discover Jobs
        </button>
        <button type="button" className="btn btn-ghost btn-lg" onClick={() => onNavigate('resume')}>
          Manage Resumes
        </button>
      </div>
    </section>

    <section className="landing-section">
      <div className="editorial-module-grid">
        {MODULES.map((m) => (
          <div
            key={m.id}
            className="editorial-module-cell"
            role="button"
            tabIndex={0}
            onClick={() => onNavigate(m.id)}
            onKeyDown={(e) => e.key === 'Enter' && onNavigate(m.id)}
          >
            <div className="stat-icon">{m.icon}</div>
            <h3 style={{ fontSize: '1.05rem', fontWeight: 700, marginTop: 4 }}>{m.title}</h3>
            <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', lineHeight: 1.55 }}>{m.text}</p>
          </div>
        ))}
      </div>
    </section>
  </div>
);
