import { fireEvent, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { ThemeProvider } from '../context/ThemeContext';

describe('CareerPilot AI — Coastal Blue UI', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.removeAttribute('data-theme');
    vi.restoreAllMocks();
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes('/api/resumes')) {
        return { ok: true, status: 200, json: async () => [] } as Response;
      }
      if (url.includes('/api/dashboard/overview')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            total_resumes: 0,
            total_analyses: 0,
            avg_resume_score: null,
            total_ats_checks: 0,
            avg_ats_score: null,
            total_improvements: 0,
            total_job_matches: 0,
            avg_match_score: null,
            interview_progress: {
              total_sessions: 0,
              total_questions: 0,
              answered_questions: 0,
              completion_rate_pct: 0,
              avg_evaluation_score: null,
            },
            total_applications: 0,
            applications_by_status: {},
            recent_analyses: [],
            recent_activities: [],
          }),
        } as Response;
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          status: 'ok',
          ai_configured: false,
          model: 'openai/gpt-4o-mini',
          base_url: 'https://openrouter.ai/api/v1',
          database_type: 'SQLite',
          max_upload_size_mb: 10,
          message: 'OPENROUTER_API_KEY is missing.',
        }),
      } as Response;
    });
  });

  it('renders the Dark Futuristic Coastal Blue landing page and all core modules', async () => {
    render(
      <ThemeProvider>
        <App />
      </ThemeProvider>
    );

    expect(await screen.findByText('Set API key')).toBeInTheDocument();
    expect(screen.getByText('CareerPilot AI')).toBeInTheDocument();
    expect(screen.getByText('Job Discovery')).toBeInTheDocument();
    expect(screen.getByText('Resumes')).toBeInTheDocument();
    expect(screen.getByText('Tracker')).toBeInTheDocument();
    expect(screen.getByText('ATS Analyzer')).toBeInTheDocument();
    expect(screen.getByText('Improver')).toBeInTheDocument();
    expect(screen.getByText('Interview Prep')).toBeInTheDocument();
    expect(screen.getByText('AI Assistant')).toBeInTheDocument();
    expect(screen.getByText('Intelligence')).toBeInTheDocument();
    expect(screen.getByText('Alerts')).toBeInTheDocument();
  });

  it('switches between Dark, Light, and System themes and persists preference', async () => {
    render(
      <ThemeProvider>
        <App />
      </ThemeProvider>
    );

    await screen.findByText('Set API key');
    // Default is dark futuristic
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');

    fireEvent.click(screen.getByRole('button', { name: /Light/i }));
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');
    expect(localStorage.getItem('careerpilot-theme')).toBe('light');

    fireEvent.click(screen.getByRole('button', { name: /Dark/i }));
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    expect(localStorage.getItem('careerpilot-theme')).toBe('dark');

    fireEvent.click(screen.getByRole('button', { name: /Auto/i }));
    expect(localStorage.getItem('careerpilot-theme')).toBe('system');
  });

  it('opens the collapsible sidebar dashboard shell with all navigation items', async () => {
    render(
      <ThemeProvider>
        <App />
      </ThemeProvider>
    );

    fireEvent.click(await screen.findByRole('button', { name: /Open Dashboard/i }));
    expect(await screen.findByRole('button', { name: /Collapse sidebar/i })).toBeInTheDocument();
    const sidebarNav = screen.getByRole('navigation', { name: /Main navigation/i });
    expect(within(sidebarNav).getByRole('button', { name: 'Job Hunter' })).toBeInTheDocument();
    expect(within(sidebarNav).getByRole('button', { name: 'Resume Improver' })).toBeInTheDocument();
    expect(within(sidebarNav).getByRole('button', { name: 'ATS Analysis' })).toBeInTheDocument();
    expect(within(sidebarNav).getByRole('button', { name: 'Interview Coach' })).toBeInTheDocument();
    expect(within(sidebarNav).getByRole('button', { name: 'AI Assistant' })).toBeInTheDocument();
    expect(within(sidebarNav).getByRole('button', { name: 'Intelligence' })).toBeInTheDocument();
    expect(within(sidebarNav).getByRole('button', { name: 'Settings' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Collapse sidebar/i }));
    expect(screen.getByRole('button', { name: /Expand sidebar/i })).toBeInTheDocument();
  });
});
