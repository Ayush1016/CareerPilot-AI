import React, { useCallback, useEffect, useState } from 'react';
import {
  Bell,
  Briefcase,
  ChevronLeft,
  ChevronRight,
  Compass,
  FileSearch,
  Kanban,
  LayoutDashboard,
  LineChart,
  Menu,
  MessageSquare,
  Mic,
  Radar,
  Settings,
  ShieldCheck,
  Sparkles,
  Target,
  X,
} from 'lucide-react';
import { api } from './services/api';
import { ConfigModal } from './components/ConfigModal';
import { ThemeSwitcher } from './components/ThemeSwitcher';
import { LandingPage } from './pages/LandingPage';
import { DashboardWorkspace } from './pages/DashboardWorkspace';
import { JobHunterWorkspace } from './pages/JobHunterWorkspace';
import { ResumeAnalyzerWorkspace } from './pages/ResumeAnalyzerWorkspace';
import { AtsAnalyzerWorkspace } from './pages/AtsAnalyzerWorkspace';
import { ResumeImproverWorkspace } from './pages/ResumeImproverWorkspace';
import { JobMatchWorkspace } from './pages/JobMatchWorkspace';
import { InterviewPrepWorkspace } from './pages/InterviewPrepWorkspace';
import { ApplicationTrackerWorkspace } from './pages/ApplicationTrackerWorkspace';
import { AssistantWorkspace } from './pages/AssistantWorkspace';
import { IntelligenceWorkspace } from './pages/IntelligenceWorkspace';
import { NotificationsWorkspace } from './pages/NotificationsWorkspace';
import type { ConfigStatus, ResumeSummary, WorkspaceId } from './types';

type AppWorkspace = Exclude<WorkspaceId, 'landing'>;

interface NavEntry {
  id: AppWorkspace;
  group: 'Core' | 'Optimize' | 'Intelligence' | 'System';
  label: string;
  title: string;
  desc: string;
  icon: React.ReactNode;
  notifTab?: 'alerts' | 'settings';
}

const NAV_ITEMS: NavEntry[] = [
  { id: 'dashboard', group: 'Core', label: 'Dashboard', title: 'Dashboard', desc: 'Your real-time career health, matches, and activity.', icon: <LayoutDashboard size={17} /> },
  { id: 'resume', group: 'Core', label: 'Resume', title: 'Resume Workspace', desc: 'Manage resumes, verified experience dates, and 8-factor scores.', icon: <FileSearch size={17} /> },
  { id: 'job_hunter', group: 'Core', label: 'Job Hunter', title: 'Job Hunter', desc: 'India & Global discovery with transparent match scoring.', icon: <Radar size={17} /> },
  { id: 'applications', group: 'Core', label: 'Applications', title: 'Application Tracker', desc: 'Track every stage from shortlisted to offer.', icon: <Kanban size={17} /> },

  { id: 'improver', group: 'Optimize', label: 'Resume Improver', title: 'Resume Improver', desc: 'Factual rewrites for summaries, experience, and projects.', icon: <Sparkles size={17} /> },
  { id: 'ats', group: 'Optimize', label: 'ATS Analysis', title: 'ATS Analysis', desc: 'Keyword coverage and parseability against any JD.', icon: <ShieldCheck size={17} /> },
  { id: 'job_match', group: 'Optimize', label: 'Job Match', title: 'Job Match', desc: 'Explainable role-to-resume compatibility breakdown.', icon: <Target size={17} /> },
  { id: 'interview', group: 'Optimize', label: 'Interview Coach', title: 'Interview Coach', desc: 'Technical & behavioral practice with scored feedback.', icon: <Mic size={17} /> },

  { id: 'assistant', group: 'Intelligence', label: 'AI Assistant', title: 'AI Career Assistant', desc: 'RAG-grounded answers citing your resume and saved jobs.', icon: <MessageSquare size={17} /> },
  { id: 'intelligence', group: 'Intelligence', label: 'Intelligence', title: 'Career Intelligence', desc: 'Skill gaps, roadmap, companies, salaries, and trends.', icon: <LineChart size={17} /> },

  { id: 'notifications', group: 'System', label: 'Alerts', title: 'Alerts & Notifications', desc: 'Job alerts, expiry notices, reminders, and scheduler.', icon: <Bell size={17} />, notifTab: 'alerts' },
];

export const App: React.FC = () => {
  const [active, setActive] = useState<WorkspaceId>('landing');
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifTab, setNotifTab] = useState<'alerts' | 'settings'>('alerts');
  const [config, setConfig] = useState<ConfigStatus | null>(null);
  const [configOpen, setConfigOpen] = useState(false);
  const [resumes, setResumes] = useState<ResumeSummary[]>([]);

  const refreshConfig = useCallback(async () => {
    try {
      setConfig(await api.getConfigStatus());
    } catch {
      setConfig(null);
    }
  }, []);

  const refreshResumes = useCallback(async () => {
    try {
      setResumes(await api.listResumes());
    } catch {
      // backend may still be starting
    }
  }, []);

  useEffect(() => {
    void refreshConfig();
    void refreshResumes();
  }, [refreshConfig, refreshResumes]);

  const go = (ws: WorkspaceId, targetNotifTab: 'alerts' | 'settings' = 'alerts') => {
    setNotifTab(targetNotifTab);
    setActive(ws);
    setMobileOpen(false);
    window.scrollTo({ top: 0 });
  };

  const modal = (
    <ConfigModal
      isOpen={configOpen}
      onClose={() => setConfigOpen(false)}
      config={config}
      onRefresh={refreshConfig}
    />
  );

  if (active === 'landing') {
    return (
      <>
        <LandingPage onNavigate={go} config={config} onOpenConfig={() => setConfigOpen(true)} />
        {modal}
      </>
    );
  }

  const meta = NAV_ITEMS.find((n) => n.id === active) || NAV_ITEMS[0];
  const openConfig = () => setConfigOpen(true);

  return (
    <div className="cp-shell">
      <div
        className={`cp-mobile-backdrop ${mobileOpen ? 'open' : ''}`}
        onClick={() => setMobileOpen(false)}
      />

      <aside className={`cp-sidebar ${collapsed ? 'collapsed' : ''} ${mobileOpen ? 'mobile-open' : ''}`}>
        <div className="cp-sidebar-top">
          <button type="button" className="brand-mark" onClick={() => go('landing')} title="CareerPilot AI">
            <span className="brand-glyph">
              <Compass size={18} />
            </span>
            {!collapsed && (
              <div style={{ textAlign: 'left', minWidth: 0 }}>
                <div className="brand-wordmark">CareerPilot AI</div>
                <div className="brand-sub">Career Intelligence</div>
              </div>
            )}
          </button>

          {!collapsed && (
            <button
              type="button"
              className="cp-collapse-btn"
              onClick={() => setCollapsed(true)}
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
            >
              <ChevronLeft size={15} />
            </button>
          )}
        </div>

        <nav className="cp-sidebar-nav" aria-label="Main navigation">
          {collapsed && (
            <button
              type="button"
              className="cp-nav-item"
              onClick={() => setCollapsed(false)}
              title="Expand sidebar"
              aria-label="Expand sidebar"
            >
              <ChevronRight size={17} />
            </button>
          )}

          {(['Core', 'Optimize', 'Intelligence', 'System'] as const).map((group) => (
            <React.Fragment key={group}>
              <div className="cp-nav-group">{group}</div>
              {NAV_ITEMS.filter((item) => item.group === group).map((item) => {
                const isSelected = active === item.id && (item.id !== 'notifications' || notifTab === 'alerts');
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`cp-nav-item ${isSelected ? 'active' : ''}`}
                    onClick={() => go(item.id, item.notifTab || 'alerts')}
                    title={collapsed ? item.label : undefined}
                  >
                    {item.icon}
                    {!collapsed && <span>{item.label}</span>}
                  </button>
                );
              })}
            </React.Fragment>
          ))}

          <button
            type="button"
            className={`cp-nav-item ${active === 'notifications' && notifTab === 'settings' ? 'active' : ''}`}
            onClick={() => go('notifications', 'settings')}
            title={collapsed ? 'Settings' : undefined}
          >
            <Settings size={17} />
            {!collapsed && <span>Settings</span>}
          </button>
        </nav>

        <div className="cp-sidebar-footer">
          <button
            type="button"
            className="cp-ai-status-btn"
            onClick={openConfig}
            title={config?.ai_configured ? `OpenRouter Ready (${config.model})` : 'Configure OpenRouter API Key'}
          >
            <span className={`status-dot ${config?.ai_configured ? 'online' : 'warning'}`} />
            {!collapsed && (
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ fontWeight: 700, fontSize: '0.78rem' }}>
                  {config?.ai_configured ? 'OpenRouter Ready' : 'Set API Key'}
                </div>
                <div style={{ fontSize: '0.68rem', color: '#7ea1bc', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {config ? config.model : 'Check backend'}
                </div>
              </div>
            )}
          </button>
          {!collapsed && <ThemeSwitcher />}
        </div>
      </aside>

      <div className={`cp-main ${collapsed ? 'collapsed' : ''}`}>
        <header className="cp-topbar">
          <div className="cp-topbar-left">
            <button
              type="button"
              className="cp-mobile-toggle"
              aria-label="Toggle navigation"
              onClick={() => setMobileOpen((v) => !v)}
            >
              {mobileOpen ? <X size={18} /> : <Menu size={18} />}
            </button>
            <div style={{ minWidth: 0 }}>
              <div className="page-eyebrow">
                <Briefcase size={11} style={{ display: 'inline', verticalAlign: '-1px', marginRight: 5 }} />
                CareerPilot AI
              </div>
              <h1 className="page-heading">
                {active === 'notifications' && notifTab === 'settings' ? 'Settings & Scheduler' : meta.title}
              </h1>
            </div>
          </div>

          <div className="header-controls">
            <button type="button" className="btn btn-secondary btn-sm" onClick={openConfig}>
              <span className={`status-dot ${config?.ai_configured ? 'online' : 'warning'}`} />
              {config?.ai_configured ? 'AI Ready' : 'Set API Key'}
            </button>
            <ThemeSwitcher compact />
          </div>
        </header>

        <main className="workspace-container">
          {active === 'dashboard' && <DashboardWorkspace onNavigate={go} onOpenConfig={openConfig} />}
          {active === 'job_hunter' && (
            <JobHunterWorkspace
              resumes={resumes}
              onResumesChanged={refreshResumes}
              onOpenConfig={openConfig}
              onNavigate={go}
            />
          )}
          {active === 'resume' && (
            <ResumeAnalyzerWorkspace
              resumes={resumes}
              onResumesChanged={refreshResumes}
              onOpenConfig={openConfig}
            />
          )}
          {active === 'ats' && (
            <AtsAnalyzerWorkspace resumes={resumes} onResumesChanged={refreshResumes} onOpenConfig={openConfig} />
          )}
          {active === 'improver' && <ResumeImproverWorkspace onOpenConfig={openConfig} />}
          {active === 'job_match' && (
            <JobMatchWorkspace resumes={resumes} onResumesChanged={refreshResumes} onOpenConfig={openConfig} />
          )}
          {active === 'interview' && (
            <InterviewPrepWorkspace resumes={resumes} onResumesChanged={refreshResumes} onOpenConfig={openConfig} />
          )}
          {active === 'applications' && <ApplicationTrackerWorkspace />}
          {active === 'assistant' && <AssistantWorkspace resumes={resumes} onOpenConfig={openConfig} />}
          {active === 'intelligence' && <IntelligenceWorkspace resumes={resumes} />}
          {active === 'notifications' && <NotificationsWorkspace onNavigate={go} initialTab={notifTab} />}
        </main>
      </div>
      {modal}
    </div>
  );
};
