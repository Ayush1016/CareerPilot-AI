import type {
  ApplicationPackage,
  ApplicationStatus,
  ATSAnalysis,
  ConfigStatus,
  DashboardOverview,
  DiscoveredJob,
  DiscoverJobsSummary,
  EmploymentRecord,
  ImprovementSectionType,
  InterviewQuestion,
  InterviewSession,
  JobApplication,
  JobEvaluation,
  JobHunterDashboard,
  JobMatch,
  JobSourceStatus,
  ResumeAnalysis,
  ResumeDetail,
  ResumeImprovement,
  ResumeProfile,
  ResumeSummary,
  SmartTrackerAnalytics,
  TailoredResume,
} from '../types';

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8765').replace(
  /\/$/,
  ''
);

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }

  get isMissingApiKey(): boolean {
    return this.code === 'API_KEY_MISSING' || this.status === 503;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, options);
  } catch {
    throw new ApiError(
      `Cannot connect to CareerPilot backend at ${API_BASE}. Ensure the FastAPI server is running.`,
      0,
      'NETWORK_ERROR'
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    // Non-JSON response
  }

  if (!response.ok) {
    const body = data as Record<string, unknown> | null;
    const detail = body?.detail;
    if (detail && typeof detail === 'object') {
      const detailObj = detail as Record<string, string>;
      throw new ApiError(
        detailObj.message || 'Request failed.',
        response.status,
        detailObj.error_code
      );
    }
    if (typeof detail === 'string') {
      throw new ApiError(detail, response.status);
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string; loc?: unknown[] };
      const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : '';
      throw new ApiError(
        `${field ? `${String(field)}: ` : ''}${first.msg || 'Validation error'}`,
        response.status
      );
    }
    throw new ApiError(`Request failed with status ${response.status}`, response.status);
  }

  return data as T;
}

export const api = {
  // System & Dashboard
  getConfigStatus: () => request<ConfigStatus>('/api/config/status'),
  getDashboardOverview: () => request<DashboardOverview>('/api/dashboard/overview'),

  // Resumes
  listResumes: () => request<ResumeSummary[]>('/api/resumes'),
  getResume: (id: number) => request<ResumeDetail>(`/api/resumes/${id}`),
  renameResume: (id: number, displayName: string) =>
    request<ResumeSummary>(`/api/resumes/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ display_name: displayName }),
    }),
  activateResume: (id: number) =>
    request<ResumeSummary>(`/api/resumes/${id}/activate`, { method: 'POST' }),
  getResumeFileUrl: (id: number) => `${API_BASE}/api/resumes/${id}/file`,
  deleteResume: (id: number) => request<void>(`/api/resumes/${id}`, { method: 'DELETE' }),
  uploadResumeOnly: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<ResumeDetail>('/api/resumes/upload', { method: 'POST', body: form });
  },
  uploadAndAnalyzeResume: (params: { file?: File; resumeId?: number }) => {
    const form = new FormData();
    if (params.file) form.append('file', params.file);
    if (params.resumeId !== undefined) form.append('resume_id', String(params.resumeId));
    return request<ResumeAnalysis>('/api/resumes/analyze', { method: 'POST', body: form });
  },
  listResumeAnalyses: () => request<ResumeAnalysis[]>('/api/resumes/analyses'),
  getResumeAnalysis: (id: number) => request<ResumeAnalysis>(`/api/resumes/analyses/${id}`),

  // ATS Analyzer
  runAtsAnalysis: (params: {
    resumeId?: number;
    resumeFile?: File;
    jobTitle?: string;
    jobDescription?: string;
    jdFile?: File;
  }) => {
    const form = new FormData();
    if (params.resumeId !== undefined) form.append('resume_id', String(params.resumeId));
    if (params.resumeFile) form.append('resume_file', params.resumeFile);
    if (params.jobTitle) form.append('job_title', params.jobTitle);
    if (params.jobDescription) form.append('job_description', params.jobDescription);
    if (params.jdFile) form.append('jd_file', params.jdFile);
    return request<ATSAnalysis>('/api/ats/analyze', { method: 'POST', body: form });
  },
  listAtsHistory: () => request<ATSAnalysis[]>('/api/ats/history'),

  // AI Resume Improver
  improveResumeContent: (payload: {
    section_type: ImprovementSectionType;
    content: string;
    target_role?: string;
    job_context?: string;
  }) =>
    request<ResumeImprovement>('/api/improver/improve', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  listImprovementHistory: () => request<ResumeImprovement[]>('/api/improver/history'),

  // Job Matching
  runJobMatch: (params: {
    resumeId?: number;
    resumeFile?: File;
    roleTitle?: string;
    companyName?: string;
    jobDescription?: string;
    jdFile?: File;
  }) => {
    const form = new FormData();
    if (params.resumeId !== undefined) form.append('resume_id', String(params.resumeId));
    if (params.resumeFile) form.append('resume_file', params.resumeFile);
    if (params.roleTitle) form.append('role_title', params.roleTitle);
    if (params.companyName) form.append('company_name', params.companyName);
    if (params.jobDescription) form.append('job_description', params.jobDescription);
    if (params.jdFile) form.append('jd_file', params.jdFile);
    return request<JobMatch>('/api/job-match/analyze', { method: 'POST', body: form });
  },
  listJobMatchHistory: () => request<JobMatch[]>('/api/job-match/history'),

  // AI Interview Prep
  createInterviewSession: (params: {
    targetRole: string;
    companyName?: string;
    jobDescription: string;
    categoryFocus: 'mixed' | 'technical' | 'hr';
    questionCount: number;
    resumeId?: number;
    resumeFile?: File;
  }) => {
    const form = new FormData();
    form.append('target_role', params.targetRole);
    form.append('job_description', params.jobDescription);
    form.append('category_focus', params.categoryFocus);
    form.append('question_count', String(params.questionCount));
    if (params.companyName) form.append('company_name', params.companyName);
    if (params.resumeId !== undefined) form.append('resume_id', String(params.resumeId));
    if (params.resumeFile) form.append('resume_file', params.resumeFile);
    return request<InterviewSession>('/api/interviews/sessions', { method: 'POST', body: form });
  },
  listInterviewSessions: () => request<InterviewSession[]>('/api/interviews/sessions'),
  getInterviewSession: (id: number) => request<InterviewSession>(`/api/interviews/sessions/${id}`),
  submitInterviewAnswer: (questionId: number, userAnswer: string) =>
    request<InterviewQuestion>(`/api/interviews/questions/${questionId}/answer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_answer: userAnswer }),
    }),

  // Autonomous AI Job Hunter
  listJobSources: () => request<JobSourceStatus[]>('/api/job-hunter/sources'),
  getResumeJobProfile: (resumeId: number) =>
    request<ResumeProfile>(`/api/job-hunter/profile/${resumeId}`),
  updateExperienceProfile: (resumeId: number, records: EmploymentRecord[]) =>
    request<ResumeProfile>(`/api/job-hunter/profile/${resumeId}/experience`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ records }),
    }),
  resetExperienceProfile: (resumeId: number) =>
    request<ResumeProfile>(`/api/job-hunter/profile/${resumeId}/reset-experience`, {
      method: 'POST',
    }),
  getJobHunterDashboard: (resumeId?: number, searchMode: 'india' | 'global' = 'india') => {
    const usp = new URLSearchParams({ search_mode: searchMode });
    if (resumeId) usp.set('resume_id', String(resumeId));
    return request<JobHunterDashboard>(`/api/job-hunter/dashboard?${usp.toString()}`);
  },
  discoverJobs: (payload: {
    resume_id: number;
    search_mode?: 'india' | 'global';
    country?: string;
    city?: string;
    custom_roles?: string[];
    location_hint?: string;
    sources?: string[];
    max_per_source?: number;
  }) =>
    request<DiscoverJobsSummary>('/api/job-hunter/discover', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  importManualJob: (payload: {
    job_url: string;
    title: string;
    company_name: string;
    platform?: string;
    location?: string;
    work_mode?: 'Remote' | 'Hybrid' | 'On-site';
    employment_type?: string;
    experience_min_years?: number;
    experience_max_years?: number;
    salary_text?: string;
    posted_at?: string;
    description: string;
    resume_id?: number;
  }) =>
    request<DiscoveredJob>('/api/job-hunter/jobs/manual', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  searchDiscoveredJobs: (params: Record<string, string | number | boolean | undefined>) => {
    const usp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== 'All' && v !== 'all') {
        usp.set(k, String(v));
      }
    });
    const qs = usp.toString();
    return request<DiscoveredJob[]>(`/api/job-hunter/jobs${qs ? `?${qs}` : ''}`);
  },
  evaluateDiscoveredJob: (jobId: number, resumeId: number) =>
    request<JobEvaluation>(`/api/job-hunter/jobs/${jobId}/evaluate?resume_id=${resumeId}`, {
      method: 'POST',
    }),
  toggleSaveJob: (jobId: number, saved: boolean, resumeId?: number) =>
    request<DiscoveredJob>(
      `/api/job-hunter/jobs/${jobId}/save${resumeId ? `?resume_id=${resumeId}` : ''}`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ saved }),
      }
    ),
  trackDiscoveredJob: (
    jobId: number,
    payload: {
      status?: ApplicationStatus;
      resume_id?: number;
      tailored_resume_id?: number;
      notes?: string;
    }
  ) =>
    request<JobApplication>(`/api/job-hunter/jobs/${jobId}/track`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  generateTailoredResume: (resumeId: number, jobId: number) =>
    request<TailoredResume>('/api/job-hunter/tailor', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ resume_id: resumeId, job_id: jobId }),
    }),
  listTailoredResumes: (params?: { resumeId?: number; jobId?: number }) => {
    const usp = new URLSearchParams();
    if (params?.resumeId) usp.set('resume_id', String(params.resumeId));
    if (params?.jobId) usp.set('job_id', String(params.jobId));
    const qs = usp.toString();
    return request<TailoredResume[]>(`/api/job-hunter/tailored-resumes${qs ? `?${qs}` : ''}`);
  },
  getTailoredPdfUrl: (tailoredId: number) =>
    `${API_BASE}/api/job-hunter/tailored-resumes/${tailoredId}/export/pdf`,
  getTailoredDocxUrl: (tailoredId: number) =>
    `${API_BASE}/api/job-hunter/tailored-resumes/${tailoredId}/export/docx`,
  prepareApplicationPackage: (payload: {
    job_id: number;
    resume_id: number;
    tailored_resume_id?: number;
    mode: 'assisted' | 'authorized_auto';
    use_ai_answers: boolean;
  }) =>
    request<ApplicationPackage>('/api/job-hunter/applications/prepare', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  confirmAssistedSubmission: (packageId: number) =>
    request<ApplicationPackage>(
      `/api/job-hunter/applications/packages/${packageId}/confirm-assisted`,
      { method: 'POST' }
    ),
  authorizeAndSubmitApplication: (
    packageId: number,
    payload: {
      user_authorized: boolean;
      applicant_name?: string;
      applicant_email?: string;
    }
  ) =>
    request<ApplicationPackage>(
      `/api/job-hunter/applications/packages/${packageId}/authorize-submit`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    ),

  // Smart Application Tracker
  getApplicationAnalytics: () =>
    request<SmartTrackerAnalytics>('/api/applications/analytics'),
  listApplications: (status?: string) => {
    const query = status && status !== 'All' ? `?status=${encodeURIComponent(status)}` : '';
    return request<JobApplication[]>(`/api/applications${query}`);
  },
  createApplication: (payload: {
    company_name: string;
    role_title: string;
    status?: ApplicationStatus;
    platform?: string;
    location?: string;
    job_url?: string;
    salary_range?: string;
    applied_date?: string;
    follow_up_date?: string;
    interview_status?: string;
    match_score?: number;
    resume_id?: number;
    tailored_resume_id?: number;
    resume_version_used?: string;
    discovered_job_id?: number;
    submission_mode?: string;
    notes?: string;
  }) =>
    request<JobApplication>('/api/applications', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateApplication: (
    id: number,
    payload: Partial<{
      company_name: string;
      role_title: string;
      status: ApplicationStatus;
      platform: string | null;
      location: string | null;
      job_url: string | null;
      salary_range: string | null;
      applied_date: string | null;
      follow_up_date: string | null;
      interview_status: string | null;
      match_score: number | null;
      resume_version_used: string | null;
      notes: string | null;
    }>
  ) =>
    request<JobApplication>(`/api/applications/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteApplication: (id: number) =>
    request<void>(`/api/applications/${id}`, { method: 'DELETE' }),
};
