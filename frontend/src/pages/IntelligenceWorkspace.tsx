import React, { useEffect, useState } from 'react';
import { ExternalLink, Loader2 } from 'lucide-react';
import { ErrorBanner } from '../components/ErrorBanner';
import type { ResumeSummary } from '../types';

const API = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8765').replace(/\/$/, '');

interface Props {
  resumes: ResumeSummary[];
  initialTab?: 'skills' | 'companies' | 'salaries' | 'trends' | 'transitions';
}

export const IntelligenceWorkspace: React.FC<Props> = ({ resumes, initialTab = 'skills' }) => {
  const [tab, setTab] = useState(initialTab);
  const [resumeId, setResumeId] = useState<number | ''>(
    (resumes.find((r) => r.is_active) || resumes[0])?.id ?? ''
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [skillGaps, setSkillGaps] = useState<Record<string, any> | null>(null);
  const [companies, setCompanies] = useState<Array<Record<string, any>>>([]);
  const [salaries, setSalaries] = useState<Record<string, any> | null>(null);
  const [trends, setTrends] = useState<Record<string, any> | null>(null);
  const [transitions, setTransitions] = useState<Array<Record<string, any>>>([]);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  useEffect(() => {
    void (async () => {
      setLoading(true);
      setError(null);
      try {
        const rq = resumeId ? `?resume_id=${resumeId}` : '';
        const [sg, co, sa, tr, tn] = await Promise.all([
          fetch(`${API}/api/intelligence/skill-gaps${rq}`).then((r) => r.json()),
          fetch(`${API}/api/intelligence/companies`).then((r) => r.json()),
          fetch(`${API}/api/intelligence/salaries`).then((r) => r.json()),
          fetch(`${API}/api/intelligence/market-trends`).then((r) => r.json()),
          fetch(`${API}/api/intelligence/transitions${rq}`).then((r) => r.json()),
        ]);
        setSkillGaps(sg);
        setCompanies(Array.isArray(co) ? co : []);
        setSalaries(sa);
        setTrends(tr);
        setTransitions(Array.isArray(tn) ? tn : []);
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setLoading(false);
      }
    })();
  }, [resumeId]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
        <div className="segmented-tabs" style={{ flexWrap: 'wrap' }}>
          <button type="button" className={`seg-tab ${tab === 'skills' ? 'active' : ''}`} onClick={() => setTab('skills')}>Skill Gaps &amp; Roadmap</button>
          <button type="button" className={`seg-tab ${tab === 'companies' ? 'active' : ''}`} onClick={() => setTab('companies')}>Companies</button>
          <button type="button" className={`seg-tab ${tab === 'salaries' ? 'active' : ''}`} onClick={() => setTab('salaries')}>Salary Intel</button>
          <button type="button" className={`seg-tab ${tab === 'trends' ? 'active' : ''}`} onClick={() => setTab('trends')}>Market Trends</button>
          <button type="button" className={`seg-tab ${tab === 'transitions' ? 'active' : ''}`} onClick={() => setTab('transitions')}>Transitions</button>
        </div>

        <select
          className="select"
          style={{ width: 230 }}
          value={resumeId}
          onChange={(e) => setResumeId(e.target.value ? Number(e.target.value) : '')}
        >
          <option value="">Active resume</option>
          {resumes.map((r) => (
            <option key={r.id} value={r.id}>{r.display_name || r.filename}</option>
          ))}
        </select>
      </div>

      {loading ? (
        <div className="card" style={{ textAlign: 'center', padding: 48 }}>
          <Loader2 className="spin" />
        </div>
      ) : (
        <>
          {tab === 'skills' && skillGaps && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              <div className="card">
                <h3 className="card-title">Top Missing Skills Across {skillGaps.jobs_analyzed} Evaluated Jobs</h3>
                <p className="card-description" style={{ marginBottom: 14 }}>{skillGaps.note}</p>
                <div className="grid-2">
                  <div>
                    <div className="form-label" style={{ marginBottom: 8 }}>Mandatory Gaps</div>
                    <div className="chip-list">
                      {(skillGaps.top_missing_mandatory || []).map((item: any) => (
                        <span key={item.skill} className="badge badge-danger">
                          {item.skill} ({item.demand_count})
                        </span>
                      ))}
                      {(skillGaps.top_missing_mandatory || []).length === 0 && (
                        <span style={{ fontSize: '0.83rem', color: 'var(--text-muted)' }}>No mandatory gaps detected yet.</span>
                      )}
                    </div>
                  </div>
                  <div>
                    <div className="form-label" style={{ marginBottom: 8 }}>Preferred Gaps</div>
                    <div className="chip-list">
                      {(skillGaps.top_missing_preferred || []).map((item: any) => (
                        <span key={item.skill} className="badge badge-warning">
                          {item.skill} ({item.demand_count})
                        </span>
                      ))}
                      {(skillGaps.top_missing_preferred || []).length === 0 && (
                        <span style={{ fontSize: '0.83rem', color: 'var(--text-muted)' }}>No preferred gaps detected yet.</span>
                      )}
                    </div>
                  </div>
                </div>
              </div>

              {(skillGaps.roadmap || []).length > 0 && (
                <div className="grid-3">
                  {skillGaps.roadmap.map((phase: any) => (
                    <div key={phase.phase} className="card">
                      <div className="page-eyebrow">{phase.phase}</div>
                      <h4 className="card-title" style={{ marginBottom: 10 }}>{phase.focus}</h4>
                      <div className="chip-list" style={{ marginBottom: 12 }}>
                        {phase.skills.map((s: string) => (
                          <span key={s} className="badge badge-brand">{s}</span>
                        ))}
                      </div>
                      <ul className="clean-list">
                        {phase.actions.map((a: string, i: number) => (
                          <li key={i}><span>•</span><span>{a}</span></li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {tab === 'companies' && (
            <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
              <div style={{ overflowX: 'auto' }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Company</th>
                      <th>Open Roles</th>
                      <th>Locations</th>
                      <th>Top Required Skills</th>
                      <th>Disclosed Salaries</th>
                      <th>Sample Posting</th>
                    </tr>
                  </thead>
                  <tbody>
                    {companies.map((c) => (
                      <tr key={c.company_name}>
                        <td style={{ fontWeight: 700 }}>{c.company_name}</td>
                        <td className="mono">{c.open_roles_count}</td>
                        <td style={{ fontSize: '0.8rem' }}>{(c.locations || []).slice(0, 3).join(', ')}</td>
                        <td>
                          <div className="chip-list">
                            {(c.top_skills || []).slice(0, 4).map((s: string) => (
                              <span key={s} className="badge badge-neutral">{s}</span>
                            ))}
                          </div>
                        </td>
                        <td className="mono" style={{ fontSize: '0.78rem' }}>
                          {(c.disclosed_salaries || []).join(', ') || 'Not disclosed'}
                        </td>
                        <td>
                          {c.sample_roles?.[0] && (
                            <a href={c.sample_roles[0].job_url} target="_blank" rel="noreferrer" className="btn btn-ghost btn-sm">
                              {c.sample_roles[0].title.slice(0, 26)} <ExternalLink size={12} />
                            </a>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {companies.length === 0 && (
                <div style={{ padding: 32, textAlign: 'center', color: 'var(--text-muted)' }}>
                  No active jobs stored yet. Discover jobs to populate company intelligence.
                </div>
              )}
            </div>
          )}

          {tab === 'salaries' && salaries && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              <div className="grid-3">
                <div className="stat-card">
                  <div className="stat-label">Active Jobs</div>
                  <div className="stat-value">{salaries.total_jobs}</div>
                </div>
                <div className="stat-card">
                  <div className="stat-label">With Disclosed Salary</div>
                  <div className="stat-value">{salaries.jobs_with_disclosed_salary}</div>
                </div>
                <div className="stat-card">
                  <div className="stat-label">Live FX Reference</div>
                  <div style={{ fontSize: '0.92rem', fontWeight: 700, marginTop: 4 }}>
                    {salaries.fx_available ? `${salaries.fx_provider} (${salaries.fx_rate_date})` : 'Unavailable'}
                  </div>
                </div>
              </div>
              <div className="card">
                <h3 className="card-title">Salary Ranges in INR LPA (Disclosed Only)</h3>
                <p className="card-description" style={{ marginBottom: 14 }}>{salaries.disclaimer}</p>
                {(salaries.by_region_lpa || []).length > 0 ? (
                  <table className="data-table">
                    <thead><tr><th>Region</th><th>Samples</th><th>Min LPA</th><th>Avg LPA</th><th>Max LPA</th></tr></thead>
                    <tbody>
                      {salaries.by_region_lpa.map((r: any) => (
                        <tr key={r.region}>
                          <td style={{ fontWeight: 700 }}>{r.region}</td>
                          <td className="mono">{r.sample_count}</td>
                          <td className="mono">₹{r.min_lpa}</td>
                          <td className="mono">₹{r.avg_lpa}</td>
                          <td className="mono">₹{r.max_lpa}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
                    No jobs with disclosed salaries in storage yet.
                  </p>
                )}
              </div>
            </div>
          )}

          {tab === 'trends' && trends && (
            <div className="grid-2">
              <div className="card">
                <h3 className="card-title" style={{ marginBottom: 12 }}>Most Demanded Skills</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {(trends.top_in_demand_skills || []).slice(0, 10).map((s: any) => {
                    const max = trends.top_in_demand_skills[0]?.count || 1;
                    return (
                      <div key={s.skill}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem', marginBottom: 4 }}>
                          <span style={{ fontWeight: 600 }}>{s.skill}</span>
                          <span className="mono">{s.count} jobs</span>
                        </div>
                        <div className="progress-track">
                          <div className="progress-fill" style={{ width: `${Math.round((s.count / max) * 100)}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
              <div className="card">
                <h3 className="card-title" style={{ marginBottom: 12 }}>Job Freshness &amp; Breakdown</h3>
                <div className="grid-2" style={{ gap: 10, marginBottom: 14 }}>
                  <div className="surface-well"><div className="stat-label">Active</div><div className="stat-value" style={{ fontSize: '1.3rem' }}>{trends.active_jobs}</div></div>
                  <div className="surface-well"><div className="stat-label">Expired / Inactive</div><div className="stat-value" style={{ fontSize: '1.3rem' }}>{trends.expired_or_inactive_jobs}</div></div>
                </div>
                <div style={{ fontSize: '0.83rem', color: 'var(--text-secondary)', display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <div><strong>Regions:</strong> {JSON.stringify(trends.by_region)}</div>
                  <div><strong>Work Modes:</strong> {JSON.stringify(trends.by_work_mode)}</div>
                  <div><strong>Freshness:</strong> 24h ({trends.posting_freshness.last_24h}) · 3d ({trends.posting_freshness.last_3d}) · 7d ({trends.posting_freshness.last_7d}) · 30d ({trends.posting_freshness.last_30d})</div>
                </div>
              </div>
            </div>
          )}

          {tab === 'transitions' && (
            <div className="grid-2">
              {transitions.map((t) => (
                <div key={t.target_role} className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                    <h4 className="card-title">{t.target_role}</h4>
                    <span className={`badge ${t.readiness_pct >= 70 ? 'badge-success' : t.readiness_pct >= 40 ? 'badge-brand' : 'badge-neutral'}`}>
                      {t.readiness_pct}% ready
                    </span>
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginBottom: 10 }}>{t.feasibility}</div>
                  <div className="chip-list" style={{ marginBottom: 8 }}>
                    {(t.matched_skills || []).map((s: string) => <span key={s} className="badge badge-success">{s}</span>)}
                  </div>
                  <div className="chip-list">
                    {(t.skills_to_acquire || []).map((s: string) => <span key={s} className="badge badge-warning">learn {s}</span>)}
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
};
