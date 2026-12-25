import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Bookmark,
  BookmarkCheck,
  Check,
  Copy,
  Download,
  ExternalLink,
  FileText,
  GitCompare,
  Loader2,
  Plus,
  Radar,
  Send,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { ErrorBanner } from '../components/ErrorBanner';
import { ScoreRing } from '../components/ScoreRing';
import type {
  ApplicationPackage,
  DiscoveredJob,
  JobHunterDashboard,
  ResumeProfile,
  ResumeSummary,
  TailoredResume,
  WorkspaceId,
} from '../types';

interface Props {
  resumes: ResumeSummary[];
  onResumesChanged: () => Promise<void>;
  onOpenConfig: () => void;
  onNavigate: (ws: WorkspaceId) => void;
}

type Mode = 'india' | 'global';
type Category = 'best' | 'latest' | 'recent' | 'saved' | 'improve';

const INDIA_CITIES = [
  'All India', 'Delhi NCR', 'Noida', 'Greater Noida', 'Gurgaon', 'Bangalore',
  'Mumbai', 'Hyderabad', 'Pune', 'Chennai', 'Remote India',
];
const GLOBAL_COUNTRIES = [
  'All Global', 'United States', 'United Kingdom', 'Canada', 'Germany', 'UAE',
  'Singapore', 'Australia', 'Worldwide Remote', 'Other Countries',
];
const CURRENCIES = ['Original', 'INR', 'USD', 'EUR', 'GBP', 'AED', 'SGD', 'CAD', 'AUD'];

export const JobHunterWorkspace: React.FC<Props> = ({ resumes, onOpenConfig }) => {
  const [resumeId, setResumeId] = useState<number | ''>('');
  const [mode, setMode] = useState<Mode>('india');
  const [country, setCountry] = useState('All Global');
  const [city, setCity] = useState('All India');
  const [currency, setCurrency] = useState('Original');
  const [showFilters, setShowFilters] = useState(false);
  const [workMode, setWorkMode] = useState('All');
  const [employmentType, setEmploymentType] = useState('All');
  const [postedWithin, setPostedWithin] = useState('all');
  const [company, setCompany] = useState('');
  const [roleQuery, setRoleQuery] = useState('');
  const [expMin, setExpMin] = useState('');
  const [expMax, setExpMax] = useState('');
  const [salaryLpa, setSalaryLpa] = useState('');
  const [salaryMonthly, setSalaryMonthly] = useState('');
  const [salaryRaw, setSalaryRaw] = useState('');
  const [minMatch, setMinMatch] = useState('0');
  const [sortBy, setSortBy] = useState('match_score');

  const [category, setCategory] = useState<Category>('best');
  const [jobs, setJobs] = useState<DiscoveredJob[]>([]);
  const [dashboard, setDashboard] = useState<JobHunterDashboard | null>(null);
  const [profile, setProfile] = useState<ResumeProfile | null>(null);
  const [loading, setLoading] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<Error | string | null>(null);

  const [compare, setCompare] = useState<number[]>([]);
  const [showCompare, setShowCompare] = useState(false);
  const [detail, setDetail] = useState<DiscoveredJob | null>(null);
  const [detailTab, setDetailTab] = useState<'match' | 'tailor'>('match');
  const [tailored, setTailored] = useState<TailoredResume | null>(null);
  const [tailoring, setTailoring] = useState(false);
  const [pkg, setPkg] = useState<ApplicationPackage | null>(null);
  const [preparing, setPreparing] = useState(false);
  const [copied, setCopied] = useState<string | null>(null);

  const [showManual, setShowManual] = useState(false);
  const [m, setM] = useState({ url: '', title: '', company: '', location: '', description: '', salary: '' });

  useEffect(() => {
    if (resumeId === '' && resumes.length > 0) {
      setResumeId((resumes.find((r) => r.is_active) || resumes[0]).id);
    }
  }, [resumes, resumeId]);

  const params = useMemo(
    () => ({
      resume_id: resumeId || undefined,
      search_mode: mode,
      country: mode === 'global' ? country : undefined,
      city: mode === 'india' ? city : undefined,
      currency: currency === 'Original' ? undefined : currency,
      posted_within: postedWithin,
      work_mode: workMode,
      employment_type: employmentType,
      company: company.trim() || undefined,
      role_query: roleQuery.trim() || undefined,
      experience_min: expMin !== '' ? Number(expMin) : undefined,
      experience_max: expMax !== '' ? Number(expMax) : undefined,
      salary_min_lpa: salaryLpa !== '' ? Number(salaryLpa) : undefined,
      salary_min_monthly_inr: salaryMonthly !== '' ? Number(salaryMonthly) : undefined,
      salary_min: salaryRaw !== '' ? Number(salaryRaw) : undefined,
      min_match_score: Number(minMatch) > 0 ? Number(minMatch) : undefined,
      saved_only: category === 'saved' ? true : undefined,
      sort_by: category === 'latest' || category === 'recent' ? 'posted_at' : sortBy,
    }),
    [resumeId, mode, country, city, currency, postedWithin, workMode, employmentType, company, roleQuery,
      expMin, expMax, salaryLpa, salaryMonthly, salaryRaw, minMatch, category, sortBy]
  );

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.searchDiscoveredJobs(params);
      setJobs(list);
      if (resumeId) {
        const [d, p] = await Promise.all([
          api.getJobHunterDashboard(Number(resumeId), mode),
          api.getResumeJobProfile(Number(resumeId)),
        ]);
        setDashboard(d);
        setProfile(p);
      }
    } catch (err) {
      setError(err as Error);
    } finally {
      setLoading(false);
    }
  }, [params, resumeId, mode]);

  useEffect(() => {
    void load();
  }, [load]);

  const visible = useMemo(() => {
    const cutoff = Date.now() - 7 * 86400000;
    if (category === 'recent') {
      return jobs.filter((j) => j.posted_at && new Date(j.posted_at).getTime() >= cutoff);
    }
    if (category === 'improve') {
      return jobs.filter((j) => {
        const s = j.evaluation?.overall_match_pct ?? 0;
        return s >= 40 && s < 75 && (j.evaluation?.missing_mandatory_skills.length ?? 0) > 0;
      });
    }
    return jobs;
  }, [jobs, category]);

  const discover = async () => {
    if (!resumeId) {
      setError('Upload or select a resume first.');
      return;
    }
    setDiscovering(true);
    setError(null);
    try {
      const s = await api.discoverJobs({
        resume_id: Number(resumeId),
        search_mode: mode,
        country: mode === 'global' ? country : 'India',
        city: mode === 'india' ? city : undefined,
        max_per_source: 12,
      });
      setBanner(
        `Searched ${s.sources_queried.join(', ') || 'sources'} (${mode === 'india' ? 'India' : 'Global'}): ${s.total_fetched} fetched, ${s.newly_stored} new, ${s.duplicates_skipped} duplicates skipped.` +
          (s.source_warnings.length ? ` ${s.source_warnings.join(' ')}` : '')
      );
      await load();
    } catch (err) {
      setError(err as Error);
    } finally {
      setDiscovering(false);
    }
  };

  const toggleSave = async (j: DiscoveredJob) => {
    try {
      await api.toggleSaveJob(j.id, !j.is_saved, resumeId ? Number(resumeId) : undefined);
      await load();
    } catch (err) {
      setError(err as Error);
    }
  };

  const toggleCompare = (id: number) =>
    setCompare((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : prev.length >= 3 ? prev : [...prev, id]));

  const openDetail = async (j: DiscoveredJob, tab: 'match' | 'tailor') => {
    setDetail(j);
    setDetailTab(tab);
    setPkg(null);
    setTailored(null);
    if (tab === 'tailor' || true) {
      try {
        const list = await api.listTailoredResumes({ resumeId: resumeId ? Number(resumeId) : undefined, jobId: j.id });
        setTailored(list[0] || null);
      } catch {
        /* ignore */
      }
    }
  };

  const tailor = async () => {
    if (!detail || !resumeId) return;
    setTailoring(true);
    setError(null);
    try {
      setTailored(await api.generateTailoredResume(Number(resumeId), detail.id));
    } catch (err) {
      setError(err as Error);
    } finally {
      setTailoring(false);
    }
  };

  const prepare = async () => {
    if (!detail || !resumeId) return;
    setPreparing(true);
    setError(null);
    try {
      setPkg(
        await api.prepareApplicationPackage({
          job_id: detail.id,
          resume_id: Number(resumeId),
          tailored_resume_id: tailored?.id,
          mode: 'assisted',
          use_ai_answers: true,
        })
      );
    } catch (err) {
      setError(err as Error);
    } finally {
      setPreparing(false);
    }
  };

  const confirmApplied = async () => {
    if (!pkg) return;
    try {
      setPkg(await api.confirmAssistedSubmission(pkg.id));
      await load();
    } catch (err) {
      setError(err as Error);
    }
  };

  const copy = async (text: string, key: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(key);
    setTimeout(() => setCopied(null), 1500);
  };

  const importManual = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.importManualJob({
        job_url: m.url.trim(),
        title: m.title.trim(),
        company_name: m.company.trim(),
        location: m.location.trim() || 'Unspecified',
        salary_text: m.salary.trim() || undefined,
        description: m.description.trim(),
        resume_id: resumeId ? Number(resumeId) : undefined,
      });
      setShowManual(false);
      setM({ url: '', title: '', company: '', location: '', description: '', salary: '' });
      await load();
    } catch (err) {
      setError(err as Error);
    }
  };

  const fmtDate = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString() : 'Not provided by source');

  const initials = (name: string) =>
    (name || '?')
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() || '')
      .join('') || 'CP';

  const JobCard = ({ j }: { j: DiscoveredJob }) => {
    const ev = j.evaluation;
    const exp =
      j.experience_min_years !== null
        ? `${j.experience_min_years}${j.experience_max_years ? `–${j.experience_max_years}` : '+'} yrs`
        : 'Not stated';
    const matchPct = ev ? Math.round(ev.overall_match_pct) : null;
    return (
      <article className="job-row-card">
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 18, flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', gap: 14, flex: 1, minWidth: 260 }}>
            <div className="company-avatar" aria-hidden="true">{initials(j.company_name)}</div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <h3 style={{ fontSize: '1.03rem', fontWeight: 700 }}>{j.title}</h3>
              <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginTop: 2 }}>
                {j.company_name}
              </div>
              <div className="job-meta-line">
                <span>{j.location}</span>
                <span className="job-meta-dot">·</span>
                <span>{j.work_mode}</span>
                <span className="job-meta-dot">·</span>
                <span className="mono">{j.salary_display_primary}</span>
                <span className="job-meta-dot">·</span>
                <span>Exp {exp}</span>
              </div>
              {j.salary_display_secondary && (
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: 3 }}>
                  {j.salary_display_secondary}
                </div>
              )}
              <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)', marginTop: 6, display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
                <span>
                  Posted {fmtDate(j.posted_at)} · First seen {fmtDate(j.first_seen_at || j.discovered_at)}
                  {j.last_verified_at ? ` · Verified ${fmtDate(j.last_verified_at)}` : ''}
                </span>
                <span>·</span>
                <span>
                  {j.source_attributions && j.source_attributions.length > 1
                    ? j.source_attributions.map((a) => a.platform).join(' + ')
                    : j.platform}
                </span>
                {j.job_status === 'expired' && (
                  <span className="badge badge-danger" style={{ fontSize: '0.65rem' }}>Expired</span>
                )}
                {j.scam_risk_level === 'high' && (
                  <span className="badge badge-danger" style={{ fontSize: '0.65rem' }} title={(j.scam_risk_flags || []).join('; ')}>
                    High Risk
                  </span>
                )}
                {j.scam_risk_level === 'medium' && (
                  <span className="badge badge-warning" style={{ fontSize: '0.65rem' }} title={(j.scam_risk_flags || []).join('; ')}>
                    Review Risk
                  </span>
                )}
              </div>
            </div>
          </div>
          <div style={{ textAlign: 'right', minWidth: 112 }}>
            {matchPct !== null ? (
              <>
                <div className="mono" style={{ fontSize: '1.55rem', fontWeight: 700, color: matchPct >= 75 ? 'var(--accent-cyan)' : matchPct >= 52 ? 'var(--accent-electric)' : 'var(--text-primary)' }}>
                  {matchPct}%
                </div>
                <div className="progress-track" style={{ height: 5, marginTop: 4 }}>
                  <div className="progress-fill" style={{ width: `${matchPct}%` }} />
                </div>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: 3 }}>job match</div>
              </>
            ) : (
              <span className="badge badge-neutral">Not scored</span>
            )}
          </div>
        </div>

        {ev && (
          <div style={{ marginTop: 12, fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
            <div>
              <strong style={{ color: 'var(--text-primary)' }}>Why this job matches:</strong>{' '}
              {ev.score_reasons[0] || ev.suitability_explanation}
            </div>
            <div style={{ marginTop: 6, display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              {ev.matching_skills.slice(0, 5).map((s) => (
                <span key={s} className="badge badge-success">{s}</span>
              ))}
              {ev.missing_mandatory_skills.slice(0, 3).map((s) => (
                <span key={s} className="badge badge-danger">missing {s}</span>
              ))}
            </div>
          </div>
        )}

        <div style={{ marginTop: 14, display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => openDetail(j, 'match')}>
            Analyze match
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => openDetail(j, 'tailor')}>
            <Sparkles size={13} /> Tailor resume
          </button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => toggleSave(j)}>
            {j.is_saved ? <BookmarkCheck size={14} /> : <Bookmark size={14} />} {j.is_saved ? 'Saved' : 'Save'}
          </button>
          <button
            type="button"
            className={`btn btn-sm ${compare.includes(j.id) ? 'btn-primary' : 'btn-ghost'}`}
            onClick={() => toggleCompare(j.id)}
          >
            <GitCompare size={14} /> {compare.includes(j.id) ? 'Comparing' : 'Compare'}
          </button>
          <a href={j.job_url} target="_blank" rel="noopener noreferrer" className="btn btn-ghost btn-sm">
            Original posting <ExternalLink size={13} />
          </a>
        </div>
      </article>
    );
  };

  const compareJobs = jobs.filter((j) => compare.includes(j.id));
  const catCounts = {
    best: jobs.length,
    latest: jobs.length,
    recent: dashboard?.posted_last_24h_count,
    saved: dashboard?.saved_jobs_count,
    improve: dashboard?.needs_improvement_count,
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <ErrorBanner error={error} onDismiss={() => setError(null)} onOpenConfig={onOpenConfig} />
      {banner && (
        <div className="alert alert-info">
          <div style={{ flex: 1 }}>{banner}</div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setBanner(null)}><X size={14} /></button>
        </div>
      )}

      {/* Search bar */}
      <div className="card">
        <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', alignItems: 'flex-end' }}>
          <div style={{ minWidth: 220 }}>
            <label className="form-label">Resume</label>
            <select className="select" value={resumeId} onChange={(e) => setResumeId(e.target.value ? Number(e.target.value) : '')}>
              <option value="">Select a resume…</option>
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>{r.display_name || r.filename}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="form-label">Region</label>
            <div className="segmented-tabs">
              <button type="button" className={`seg-tab ${mode === 'india' ? 'active' : ''}`} onClick={() => setMode('india')}>India</button>
              <button type="button" className={`seg-tab ${mode === 'global' ? 'active' : ''}`} onClick={() => setMode('global')}>Global</button>
            </div>
          </div>

          {mode === 'india' ? (
            <div>
              <label className="form-label">City</label>
              <select className="select" value={city} onChange={(e) => setCity(e.target.value)}>
                {INDIA_CITIES.map((c) => <option key={c}>{c}</option>)}
              </select>
            </div>
          ) : (
            <div>
              <label className="form-label">Country</label>
              <select className="select" value={country} onChange={(e) => setCountry(e.target.value)}>
                {GLOBAL_COUNTRIES.map((c) => <option key={c}>{c}</option>)}
              </select>
            </div>
          )}

          <div>
            <label className="form-label">Salary currency</label>
            <select className="select" value={currency} onChange={(e) => setCurrency(e.target.value)}>
              {CURRENCIES.map((c) => <option key={c}>{c}</option>)}
            </select>
          </div>

          <button type="button" className="btn btn-secondary" onClick={() => setShowFilters((v) => !v)}>
            <SlidersHorizontal size={15} /> Filters
          </button>
          <button type="button" className="btn btn-primary" disabled={discovering || !resumeId} onClick={discover}>
            {discovering ? <Loader2 size={15} className="spin" /> : <Radar size={15} />} Find jobs
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => setShowManual(true)}>
            <Plus size={15} /> Add job URL
          </button>
        </div>

        {profile && (
          <div style={{ marginTop: 14, fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
            <strong style={{ color: 'var(--text-primary)' }}>Verified experience:</strong> {profile.experience_display}{' '}
            ({profile.verification_status}) · {profile.technical_skills.length} skills detected ·{' '}
            Suggested roles (not confirmed): {profile.inferred_titles.slice(0, 3).join(', ')}
          </div>
        )}

        {showFilters && (
          <div className="grid-4" style={{ marginTop: 18, paddingTop: 18, borderTop: '1px solid var(--border-light)', gap: 12 }}>
            <div>
              <label className="form-label">Date posted</label>
              <select className="select" value={postedWithin} onChange={(e) => setPostedWithin(e.target.value)}>
                <option value="all">Any time</option>
                <option value="24h">Last 24 hours</option>
                <option value="3d">Last 3 days</option>
                <option value="7d">Last 7 days</option>
                <option value="30d">Last 30 days</option>
                <option value="recently_discovered">Recently discovered (48h)</option>
              </select>
            </div>
            <div>
              <label className="form-label">Work mode</label>
              <select className="select" value={workMode} onChange={(e) => setWorkMode(e.target.value)}>
                <option>All</option><option>Remote</option><option>Hybrid</option><option>On-site</option>
              </select>
            </div>
            <div>
              <label className="form-label">Employment type</label>
              <select className="select" value={employmentType} onChange={(e) => setEmploymentType(e.target.value)}>
                <option>All</option><option>Full-time</option><option>Contract</option><option>Part-time</option><option>Internship</option>
              </select>
            </div>
            <div>
              <label className="form-label">Company</label>
              <input className="input" value={company} onChange={(e) => setCompany(e.target.value)} />
            </div>
            <div>
              <label className="form-label">Role keyword</label>
              <input className="input" value={roleQuery} onChange={(e) => setRoleQuery(e.target.value)} />
            </div>
            <div>
              <label className="form-label">Experience (yrs) min / max</label>
              <div style={{ display: 'flex', gap: 6 }}>
                <input className="input" type="number" min={0} value={expMin} onChange={(e) => setExpMin(e.target.value)} />
                <input className="input" type="number" min={0} value={expMax} onChange={(e) => setExpMax(e.target.value)} />
              </div>
            </div>
            {mode === 'india' ? (
              <>
                <div>
                  <label className="form-label">Min salary (LPA)</label>
                  <input className="input" type="number" min={0} placeholder="e.g. 10" value={salaryLpa} onChange={(e) => setSalaryLpa(e.target.value)} />
                </div>
                <div>
                  <label className="form-label">Min monthly (₹)</label>
                  <input className="input" type="number" min={0} placeholder="e.g. 50000" value={salaryMonthly} onChange={(e) => setSalaryMonthly(e.target.value)} />
                </div>
              </>
            ) : (
              <div>
                <label className="form-label">Min annual salary (original currency)</label>
                <input className="input" type="number" min={0} value={salaryRaw} onChange={(e) => setSalaryRaw(e.target.value)} />
              </div>
            )}
            <div>
              <label className="form-label">Min match: {minMatch}%</label>
              <input type="range" min={0} max={100} step={5} value={minMatch} onChange={(e) => setMinMatch(e.target.value)} style={{ width: '100%' }} />
            </div>
            <div>
              <label className="form-label">Sort by</label>
              <select className="select" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
                <option value="match_score">Best match</option>
                <option value="posted_at">Latest posted</option>
                <option value="experience">Experience required</option>
              </select>
            </div>
          </div>
        )}
      </div>

      {/* Categories */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div className="segmented-tabs" style={{ flexWrap: 'wrap' }}>
          {([
            ['best', 'Best matches'],
            ['latest', 'Latest jobs'],
            ['recent', 'Recently posted'],
            ['saved', 'Saved'],
            ['improve', 'Needs improvement'],
          ] as Array<[Category, string]>).map(([k, label]) => (
            <button key={k} type="button" className={`seg-tab ${category === k ? 'active' : ''}`} onClick={() => setCategory(k)}>
              {label}
              {catCounts[k] !== undefined && <span className="mono" style={{ marginLeft: 6, opacity: 0.7 }}>{catCounts[k]}</span>}
            </button>
          ))}
        </div>
        {compare.length > 0 && (
          <button type="button" className="btn btn-primary btn-sm" disabled={compare.length < 2} onClick={() => setShowCompare(true)}>
            <GitCompare size={14} /> Compare {compare.length} {compare.length < 2 ? '(select 2–3)' : ''}
          </button>
        )}
      </div>

      {loading ? (
        <div className="card" style={{ textAlign: 'center', padding: 40 }}><Loader2 className="spin" /></div>
      ) : visible.length > 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {visible.map((j) => <JobCard key={j.id} j={j} />)}
        </div>
      ) : (
        <div className="empty-state">
          <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: 6 }}>No jobs in this view</h3>
          <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', maxWidth: 460, margin: '0 auto' }}>
            Select a resume and click <strong>Find jobs</strong> to search the {mode === 'india' ? 'India' : 'global'} feeds,
            lower the minimum match, or import a specific posting with <strong>Add job URL</strong>.
          </p>
        </div>
      )}

      {/* Detail panel */}
      {detail && (
        <div className="modal-backdrop" onClick={() => setDetail(null)}>
          <div className="modal-panel" style={{ maxWidth: 860 }} onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div>
                <h3 className="card-title" style={{ fontSize: '1.1rem' }}>{detail.title}</h3>
                <p className="card-description">{detail.company_name} · {detail.location}</p>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDetail(null)}><X size={18} /></button>
            </div>

            <div className="segmented-tabs" style={{ marginBottom: 16 }}>
              <button type="button" className={`seg-tab ${detailTab === 'match' ? 'active' : ''}`} onClick={() => setDetailTab('match')}>Match analysis</button>
              <button type="button" className={`seg-tab ${detailTab === 'tailor' ? 'active' : ''}`} onClick={() => setDetailTab('tailor')}>Tailor &amp; apply</button>
            </div>

            {detailTab === 'match' && detail.evaluation && (() => {
              const ev = detail.evaluation;
              return (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                  <div style={{ display: 'flex', gap: 24, alignItems: 'center', flexWrap: 'wrap' }}>
                    <ScoreRing score={ev.overall_match_pct} label="Job-specific match" />
                    <div style={{ flex: 1, minWidth: 240, fontSize: '0.86rem', color: 'var(--text-secondary)' }}>
                      <p>{ev.suitability_explanation}</p>
                      <p style={{ marginTop: 8 }}><strong>Experience:</strong> {ev.experience_comparison}</p>
                      <p style={{ marginTop: 4 }}><strong>Location:</strong> {ev.location_compatibility}</p>
                      <p style={{ marginTop: 4 }}><strong>Salary:</strong> {ev.salary_compatibility}</p>
                    </div>
                  </div>

                  <div>
                    <div className="form-label" style={{ marginBottom: 6 }}>Reasons for this score</div>
                    <ul className="clean-list">
                      {ev.score_reasons.map((r, i) => <li key={i}><span>•</span><span>{r}</span></li>)}
                    </ul>
                  </div>

                  <div className="grid-2">
                    <div>
                      <div className="form-label" style={{ marginBottom: 6 }}>Matched skills</div>
                      <div className="chip-list">{ev.matching_skills.map((s) => <span key={s} className="badge badge-success">{s}</span>)}</div>
                    </div>
                    <div>
                      <div className="form-label" style={{ marginBottom: 6 }}>Missing mandatory</div>
                      <div className="chip-list">
                        {ev.missing_mandatory_skills.length ? ev.missing_mandatory_skills.map((s) => <span key={s} className="badge badge-danger">{s}</span>) : <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>None detected</span>}
                      </div>
                      <div className="form-label" style={{ margin: '10px 0 6px' }}>Missing preferred</div>
                      <div className="chip-list">
                        {ev.missing_preferred_skills.length ? ev.missing_preferred_skills.map((s) => <span key={s} className="badge badge-warning">{s}</span>) : <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>None detected</span>}
                      </div>
                    </div>
                  </div>

                  <div style={{ overflowX: 'auto' }}>
                    <table className="data-table">
                      <thead><tr><th>Factor</th><th>Score</th><th>Weight</th><th>Points</th><th>Rationale</th></tr></thead>
                      <tbody>
                        {ev.weight_breakdown.map((w) => (
                          <tr key={w.dimension}>
                            <td style={{ fontWeight: 600 }}>{w.dimension}</td>
                            <td className="mono">{w.raw_score_pct}%</td>
                            <td className="mono">{Math.round(w.weight * 100)}%</td>
                            <td className="mono">{w.weighted_points > 0 ? '+' : ''}{w.weighted_points}</td>
                            <td style={{ color: 'var(--text-secondary)' }}>{w.explanation}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {ev.missing_keywords_intel.length > 0 && (
                    <div>
                      <div className="form-label" style={{ marginBottom: 6 }}>Missing keyword guidance</div>
                      <ul className="clean-list">
                        {ev.missing_keywords_intel.map((k) => (
                          <li key={k.keyword}>
                            <span className="mono" style={{ fontWeight: 700, minWidth: 110 }}>{k.keyword}</span>
                            <span>{k.requirement_level} — {k.demonstrating_project_or_experience}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              );
            })()}
            {detailTab === 'match' && !detail.evaluation && (
              <p style={{ fontSize: '0.86rem', color: 'var(--text-secondary)' }}>Select a resume to score this job.</p>
            )}

            {detailTab === 'tailor' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <button type="button" className="btn btn-primary btn-sm" disabled={tailoring || !resumeId} onClick={tailor}>
                    {tailoring ? <Loader2 size={14} className="spin" /> : <Sparkles size={14} />}
                    {tailored ? 'Regenerate' : 'Generate tailored resume'}
                  </button>
                  {tailored && (
                    <>
                      <a className="btn btn-secondary btn-sm" href={api.getTailoredPdfUrl(tailored.id)} download><Download size={14} /> PDF</a>
                      <a className="btn btn-secondary btn-sm" href={api.getTailoredDocxUrl(tailored.id)} download><FileText size={14} /> DOCX</a>
                    </>
                  )}
                </div>

                {tailored && (
                  <>
                    <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                      Keyword coverage {tailored.keyword_coverage_before}% → <strong>{tailored.keyword_coverage_after}%</strong>. Your original resume is unchanged.
                    </div>
                    <div className="grid-2">
                      <div className="surface-well">
                        <div className="form-label">Original</div>
                        <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: '0.78rem', maxHeight: 280, overflowY: 'auto', margin: '6px 0 0' }}>{tailored.original_resume_text}</pre>
                      </div>
                      <div className="surface-well">
                        <div className="form-label">Tailored</div>
                        <div style={{ fontSize: '0.8rem', maxHeight: 280, overflowY: 'auto', marginTop: 6 }}>
                          <strong>{tailored.target_headline}</strong>
                          <p style={{ margin: '6px 0' }}>{tailored.tailored_summary}</p>
                          {tailored.tailored_experience.map((e, i) => (
                            <div key={i} style={{ marginTop: 8 }}>
                              <strong>{e.role} — {e.company}</strong>
                              <ul className="clean-list" style={{ marginTop: 4 }}>
                                {e.highlights.map((h, hi) => <li key={hi}><span>•</span><span>{h}</span></li>)}
                              </ul>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                    <div className="surface-well">
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <div className="form-label">Cover letter</div>
                        <button type="button" className="btn btn-ghost btn-sm" onClick={() => copy(tailored.cover_letter, 'cl')}>
                          {copied === 'cl' ? <Check size={13} /> : <Copy size={13} />} Copy
                        </button>
                      </div>
                      <div style={{ whiteSpace: 'pre-wrap', fontSize: '0.82rem', marginTop: 6 }}>{tailored.cover_letter}</div>
                    </div>
                  </>
                )}

                <div className="surface-well">
                  <div className="form-label">Assisted application</div>
                  <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', margin: '4px 0 10px' }}>
                    Prepare answers and form fields, submit on the employer's site yourself, then confirm. Nothing is submitted for you, and an application is only marked as applied after you confirm.
                  </p>
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <button type="button" className="btn btn-secondary btn-sm" disabled={preparing || !resumeId} onClick={prepare}>
                      {preparing ? <Loader2 size={14} className="spin" /> : <Send size={14} />} Prepare package
                    </button>
                    {pkg && (
                      <>
                        <a href={pkg.job_url} target="_blank" rel="noopener noreferrer" className="btn btn-secondary btn-sm">Open job page <ExternalLink size={13} /></a>
                        <button type="button" className="btn btn-primary btn-sm" onClick={confirmApplied}>I submitted — update tracker</button>
                      </>
                    )}
                  </div>
                  {pkg && (
                    <div style={{ marginTop: 12, fontSize: '0.8rem' }}>
                      <div>Status: <strong>{pkg.submission_status}</strong> · Resume: {pkg.resume_version_label}</div>
                      <div className="chip-list" style={{ marginTop: 8 }}>
                        {Object.entries(pkg.autofill_fields).map(([k, v]) => (
                          <button key={k} type="button" className="btn btn-ghost btn-sm" onClick={() => copy(v, k)} title={`Copy ${k}`}>
                            {copied === k ? <Check size={12} /> : <Copy size={12} />} {k}
                          </button>
                        ))}
                      </div>
                      {pkg.screening_answers.map((qa, i) => (
                        <div key={i} style={{ marginTop: 10 }}>
                          <strong>{qa.question}</strong>
                          <div style={{ color: 'var(--text-secondary)', whiteSpace: 'pre-wrap' }}>{qa.answer}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Compare modal */}
      {showCompare && (
        <div className="modal-backdrop" onClick={() => setShowCompare(false)}>
          <div className="modal-panel" style={{ maxWidth: 940 }} onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h3 className="card-title">Compare jobs</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowCompare(false)}><X size={18} /></button>
            </div>
            <div style={{ overflowX: 'auto' }}>
              <table className="data-table">
                <thead>
                  <tr><th></th>{compareJobs.map((j) => <th key={j.id}>{j.title}<br />{j.company_name}</th>)}</tr>
                </thead>
                <tbody>
                  {[
                    ['Job match', (j: DiscoveredJob) => j.evaluation ? `${Math.round(j.evaluation.overall_match_pct)}%` : '—'],
                    ['Location', (j: DiscoveredJob) => j.location],
                    ['Salary', (j: DiscoveredJob) => j.salary_display_primary],
                    ['Experience', (j: DiscoveredJob) => j.experience_min_years !== null ? `${j.experience_min_years}${j.experience_max_years ? `–${j.experience_max_years}` : '+'} yrs` : 'Not stated'],
                    ['Mode', (j: DiscoveredJob) => j.work_mode],
                    ['Posted', (j: DiscoveredJob) => fmtDate(j.posted_at)],
                    ['Missing mandatory', (j: DiscoveredJob) => j.evaluation?.missing_mandatory_skills.join(', ') || 'None'],
                  ].map(([label, fn]) => (
                    <tr key={label as string}>
                      <td style={{ fontWeight: 600 }}>{label as string}</td>
                      {compareJobs.map((j) => <td key={j.id}>{(fn as (j: DiscoveredJob) => string)(j)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Manual import */}
      {showManual && (
        <div className="modal-backdrop" onClick={() => setShowManual(false)}>
          <form className="modal-panel" onClick={(e) => e.stopPropagation()} onSubmit={importManual}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Add a job by URL</h3>
                <p className="card-description">For LinkedIn, Naukri or any career page. Paste the full description.</p>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowManual(false)}><X size={18} /></button>
            </div>
            <div className="form-group"><label className="form-label">Job URL *</label><input className="input" type="url" required value={m.url} onChange={(e) => setM({ ...m, url: e.target.value })} /></div>
            <div className="grid-2" style={{ gap: 12 }}>
              <div className="form-group"><label className="form-label">Title *</label><input className="input" required value={m.title} onChange={(e) => setM({ ...m, title: e.target.value })} /></div>
              <div className="form-group"><label className="form-label">Company *</label><input className="input" required value={m.company} onChange={(e) => setM({ ...m, company: e.target.value })} /></div>
              <div className="form-group"><label className="form-label">Location</label><input className="input" placeholder="e.g. Noida" value={m.location} onChange={(e) => setM({ ...m, location: e.target.value })} /></div>
              <div className="form-group"><label className="form-label">Salary (as listed)</label><input className="input" placeholder="₹12–18 LPA or $90k" value={m.salary} onChange={(e) => setM({ ...m, salary: e.target.value })} /></div>
            </div>
            <div className="form-group"><label className="form-label">Description *</label><textarea className="textarea" rows={6} required value={m.description} onChange={(e) => setM({ ...m, description: e.target.value })} /></div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button type="button" className="btn btn-secondary" onClick={() => setShowManual(false)}>Cancel</button>
              <button type="submit" className="btn btn-primary">Import &amp; score</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
